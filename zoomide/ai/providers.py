"""Chat provider presets.

Every preset speaks either the OpenAI chat-completions stream or the
Anthropic messages stream. Base URL and model stay editable so a preset is a
starting point, not a lock-in.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True, slots=True)
class ProviderPreset:
    """One built-in provider the settings dialog can select."""

    provider_id: str
    label: str
    short_label: str
    base_url: str
    default_model: str
    api_style: str
    env_var: str | None
    requires_key: bool


XAI = ProviderPreset(
    provider_id="xai",
    label="xAI (Grok)",
    short_label="xAI",
    base_url="https://api.x.ai/v1",
    default_model="grok-4",
    api_style="openai",
    env_var="XAI_API_KEY",
    requires_key=True,
)

OPENAI = ProviderPreset(
    provider_id="openai",
    label="OpenAI",
    short_label="OpenAI",
    base_url="https://api.openai.com/v1",
    default_model="gpt-4.1",
    api_style="openai",
    env_var="OPENAI_API_KEY",
    requires_key=True,
)

ANTHROPIC = ProviderPreset(
    provider_id="anthropic",
    label="Anthropic",
    short_label="Anthropic",
    base_url="https://api.anthropic.com/v1",
    default_model="claude-sonnet-4-5",
    api_style="anthropic",
    env_var="ANTHROPIC_API_KEY",
    requires_key=True,
)

OLLAMA = ProviderPreset(
    provider_id="ollama",
    label="Ollama / Local",
    short_label="Ollama",
    base_url="http://localhost:11434/v1",
    default_model="llama3.2",
    api_style="openai",
    env_var=None,
    requires_key=False,
)

CUSTOM = ProviderPreset(
    provider_id="custom",
    label="Custom OpenAI-compatible",
    short_label="Custom",
    base_url="http://localhost:8080/v1",
    default_model="gpt-4.1",
    api_style="openai",
    env_var=None,
    requires_key=False,
)

PRESETS: tuple[ProviderPreset, ...] = (XAI, OPENAI, ANTHROPIC, OLLAMA, CUSTOM)

PRESET_BY_ID: Mapping[str, ProviderPreset] = MappingProxyType(
    {preset.provider_id: preset for preset in PRESETS}
)

DEFAULT_PROVIDER_ID = XAI.provider_id


def get_preset(provider_id: str) -> ProviderPreset:
    """Return a known preset, falling back to the custom endpoint."""
    return PRESET_BY_ID.get(provider_id, CUSTOM)
