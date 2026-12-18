"""AI provider settings stored under the XDG config directory.

The file may contain API keys. It is written with mode ``0600`` and the
directory with mode ``0700``. A stored key wins over the provider's
environment variable. Environment values are never copied into the file.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from zoomide.ai.providers import (
    DEFAULT_PROVIDER_ID,
    PRESETS,
    ProviderPreset,
    get_preset,
)

SETTINGS_FILENAME = "settings.json"


@dataclass(slots=True)
class ProviderSettings:
    """Editable endpoint settings for one provider."""

    model: str
    base_url: str
    api_key: str = ""

    def __repr__(self) -> str:
        return (
            f"ProviderSettings(model={self.model!r}, base_url={self.base_url!r}, "
            f"has_key={bool(self.api_key.strip())})"
        )


def _blank_providers() -> dict[str, ProviderSettings]:
    return {
        preset.provider_id: ProviderSettings(
            model=preset.default_model,
            base_url=preset.base_url,
        )
        for preset in PRESETS
    }


@dataclass(slots=True)
class AISettings:
    """Active provider plus the saved fields for every preset."""

    active_provider: str = DEFAULT_PROVIDER_ID
    providers: dict[str, ProviderSettings] | None = None

    def __post_init__(self) -> None:
        if self.providers is None:
            self.providers = _blank_providers()
        else:
            filled = _blank_providers()
            filled.update(self.providers)
            self.providers = filled
        if self.active_provider not in self.providers:
            self.active_provider = DEFAULT_PROVIDER_ID

    def __repr__(self) -> str:
        active = self.active()
        return (
            f"AISettings(active_provider={self.active_provider!r}, "
            f"model={active.model!r}, base_url={active.base_url!r}, "
            f"has_key={bool(active.api_key.strip())})"
        )

    def _map(self) -> dict[str, ProviderSettings]:
        if self.providers is None:
            self.providers = _blank_providers()
        return self.providers

    def preset(self) -> ProviderPreset:
        return get_preset(self.active_provider)

    def active(self) -> ProviderSettings:
        provider_id = self.preset().provider_id
        providers = self._map()
        if provider_id not in providers:
            preset = self.preset()
            providers[provider_id] = ProviderSettings(
                model=preset.default_model,
                base_url=preset.base_url,
            )
        return providers[provider_id]

    def effective_api_key(self, environ: Mapping[str, str] | None = None) -> str:
        """Stored key, or the provider's environment variable when none is stored."""
        stored = self.active().api_key.strip()
        if stored:
            return stored
        env_var = self.preset().env_var
        if not env_var:
            return ""
        source = os.environ if environ is None else environ
        return source.get(env_var, "").strip()

    def has_credentials(self, environ: Mapping[str, str] | None = None) -> bool:
        if not self.preset().requires_key:
            return True
        return bool(self.effective_api_key(environ))

    def missing_key_message(self) -> str:
        preset = self.preset()
        extra = f" or set {preset.env_var}" if preset.env_var else ""
        return (
            f"No API key is configured for {preset.label}. "
            f"Add one in Settings{extra}."
        )

    def to_dict(self) -> dict[str, object]:
        providers = self._map()
        return {
            "active_provider": self.active_provider,
            "providers": {
                preset.provider_id: {
                    "api_key": providers[preset.provider_id].api_key,
                    "base_url": providers[preset.provider_id].base_url,
                    "model": providers[preset.provider_id].model,
                }
                for preset in PRESETS
            },
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_dict(cls, payload: object) -> AISettings:
        settings = cls()
        if not isinstance(payload, dict):
            return settings
        active = payload.get("active_provider")
        if isinstance(active, str) and active in {preset.provider_id for preset in PRESETS}:
            settings.active_provider = active
        raw_providers = payload.get("providers")
        if not isinstance(raw_providers, dict):
            return settings
        providers = settings._map()
        for preset in PRESETS:
            raw = raw_providers.get(preset.provider_id)
            if not isinstance(raw, dict):
                continue
            current = providers[preset.provider_id]
            model = raw.get("model")
            base_url = raw.get("base_url")
            api_key = raw.get("api_key")
            if isinstance(model, str) and model.strip():
                current.model = model.strip()
            if isinstance(base_url, str) and base_url.strip():
                current.base_url = base_url.strip()
            if isinstance(api_key, str):
                current.api_key = api_key.strip()
        return settings

    def copy(self) -> AISettings:
        return AISettings.from_dict(self.to_dict())


def config_dir(
    environ: Mapping[str, str] | None = None,
    *,
    home: Path | None = None,
) -> Path:
    """Return ``$XDG_CONFIG_HOME/zoomide`` or ``~/.config/zoomide``."""
    source = os.environ if environ is None else environ
    xdg = source.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "zoomide"
    base = home if home is not None else Path.home()
    return base / ".config" / "zoomide"


def settings_path(
    environ: Mapping[str, str] | None = None,
    *,
    home: Path | None = None,
) -> Path:
    return config_dir(environ, home=home) / SETTINGS_FILENAME


def load_settings(path: Path | None = None) -> AISettings:
    """Load settings, or defaults when the file is missing or unreadable."""
    file_path = path or settings_path()
    try:
        raw = file_path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        return AISettings()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return AISettings()
    return AISettings.from_dict(payload)


def save_settings(settings: AISettings, path: Path | None = None) -> Path:
    """Write settings so the file mode is ``0600`` regardless of umask."""
    destination = path or settings_path()
    _write_private(destination, settings.to_json().encode("utf-8"))
    return destination


def _write_private(path: Path, data: bytes) -> None:
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    temporary = directory / f".{path.name}.{os.getpid()}.tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            view = view[written:]
        os.fsync(fd)
    except Exception:
        os.close(fd)
        temporary.unlink(missing_ok=True)
        raise
    os.close(fd)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)
    os.chmod(path, 0o600)
