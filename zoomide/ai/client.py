"""Streaming chat client with no vendor SDK.

Connections use :mod:`http.client` directly. That avoids environment proxies
(which would see the ``Authorization`` header) and does not follow redirects.
Cancellation is cooperative: the read timeout is short, and the caller sets
a :class:`threading.Event`.
"""

from __future__ import annotations

import json
import socket
import threading
import urllib.parse
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import http.client

from zoomide import __version__
from zoomide.ai.providers import ProviderPreset
from zoomide.ai.settings import AISettings

DEFAULT_SYSTEM_PROMPT = (
    "You are ZoomIDE's project assistant. Help the user understand and "
    "change the code in front of them. Be concise, precise, and practical. "
    "When project context is provided, treat it as the current zoom and "
    "prefer it over guesses about files you cannot see."
)

ANTHROPIC_VERSION = "2023-06-01"
ANTHROPIC_MAX_TOKENS = 4096
_CONNECT_TIMEOUT_SECONDS = 30
_READ_POLL_SECONDS = 0.4
_ERROR_BODY_LIMIT = 16384
_SECRET_HEADER_NAMES = {"authorization", "x-api-key"}


class ChatError(Exception):
    """A provider or configuration failure safe to show in the transcript."""


@dataclass(frozen=True, slots=True)
class ChatRequest:
    """One fully built request. The repr never includes credential headers."""

    url: str
    headers: tuple[tuple[str, str], ...]
    payload: bytes
    api_style: str

    def header_map(self) -> dict[str, str]:
        return dict(self.headers)

    def __repr__(self) -> str:
        visible = [
            (name, "***" if name.lower() in _SECRET_HEADER_NAMES else value)
            for name, value in self.headers
        ]
        return (
            f"ChatRequest(url={self.url!r}, headers={visible!r}, "
            f"api_style={self.api_style!r})"
        )


class ChatTransport(Protocol):
    """Yields raw HTTP lines for one request until ``cancel`` is set."""

    def iter_lines(
        self,
        request: ChatRequest,
        cancel: threading.Event,
    ) -> Iterator[bytes]:
        """Yield response lines, stopping when ``cancel`` is set."""


class ChatClient:
    """Conversation state and request builder.

    ``system_prompt`` and :meth:`set_project_context` are the hooks later
    panes use to inject the active zoom, file tree, or AST catalog. The
    history of user and assistant turns is kept separately.
    """

    def __init__(
        self,
        settings: AISettings | None = None,
        transport: ChatTransport | None = None,
    ) -> None:
        self.settings = settings if settings is not None else AISettings()
        self.transport: ChatTransport = transport if transport is not None else HttpTransport()
        self.system_prompt = DEFAULT_SYSTEM_PROMPT
        self.project_context = ""
        self.history: list[dict[str, str]] = []

    def set_project_context(self, text: str) -> None:
        """Replace the injected project or zoom context. Empty clears it."""
        self.project_context = text or ""

    def composed_system_prompt(self) -> str:
        base = (self.system_prompt or "").strip()
        context = (self.project_context or "").strip()
        if not context:
            return base
        if not base:
            return f"# Active project context\n{context}"
        return f"{base}\n\n# Active project context\n{context}"

    def add_user_message(self, text: str) -> None:
        self.history.append({"role": "user", "content": text})

    def add_assistant_message(self, text: str) -> None:
        self.history.append({"role": "assistant", "content": text})

    def reset_history(self) -> None:
        """Clear the conversation. System prompt and project context stay."""
        self.history.clear()

    def ensure_ready(self) -> None:
        if not self.settings.has_credentials():
            raise ChatError(self.settings.missing_key_message())

    def build_request(self) -> ChatRequest:
        """Build the next request from the current history and settings."""
        self.ensure_ready()
        settings = self.settings
        preset = settings.preset()
        active = settings.active()
        model = active.model.strip()
        if not model:
            raise ChatError("Enter a model name in AI Provider Settings.")
        url = endpoint_url(active.base_url, preset.api_style)
        messages = _conversation(self.history)
        if not messages:
            raise ChatError("There is no message to send.")
        system = self.composed_system_prompt()
        if preset.api_style == "anthropic":
            body: dict[str, Any] = {
                "max_tokens": ANTHROPIC_MAX_TOKENS,
                "messages": messages,
                "model": model,
                "stream": True,
            }
            if system:
                body["system"] = system
        else:
            payload_messages = (
                [{"role": "system", "content": system}] if system else []
            ) + messages
            body = {"messages": payload_messages, "model": model, "stream": True}
        key = settings.effective_api_key()
        headers = _headers(preset, key)
        payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return ChatRequest(
            url=url,
            headers=tuple(headers.items()),
            payload=payload,
            api_style=preset.api_style,
        )

    def stream_request(
        self,
        request: ChatRequest,
        cancel: threading.Event,
    ) -> Iterator[str]:
        """Yield text tokens for a request built by :meth:`build_request`."""
        secret = request_secret(request)
        lines = self.transport.iter_lines(request, cancel)
        parser = (
            iter_anthropic_tokens
            if request.api_style == "anthropic"
            else iter_openai_tokens
        )
        tokens = parser(lines)
        try:
            for token in tokens:
                if cancel.is_set():
                    break
                if token:
                    yield token
        except ChatError as exc:
            raise ChatError(redact_secrets(str(exc), [secret])) from None
        finally:
            _close_iterator(tokens)
            _close_iterator(lines)


class HttpTransport:
    """POST a chat request and yield the response body one line at a time."""

    def iter_lines(
        self,
        request: ChatRequest,
        cancel: threading.Event,
    ) -> Iterator[bytes]:
        parts = urllib.parse.urlsplit(request.url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ChatError("The provider URL is not valid.")
        host = parts.hostname.encode("idna").decode("ascii")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"
        connection = self._connect(parts.scheme, host, port)
        try:
            try:
                connection.request(
                    "POST",
                    path,
                    body=request.payload,
                    headers=request.header_map(),
                )
                response = connection.getresponse()
            except (http.client.HTTPException, OSError):
                if cancel.is_set():
                    return
                raise ChatError("Could not reach the provider.") from None
            if response.status != 200:
                raw = response.read(_ERROR_BODY_LIMIT)
                raise ChatError(_http_error(response.status, raw))
            sock = getattr(connection, "sock", None)
            if sock is not None:
                sock.settimeout(_READ_POLL_SECONDS)
            while True:
                if cancel.is_set():
                    break
                try:
                    line = response.readline()
                except (TimeoutError, socket.timeout):
                    continue
                except (http.client.HTTPException, OSError):
                    if cancel.is_set():
                        break
                    raise ChatError("The connection to the provider was interrupted.") from None
                if cancel.is_set():
                    break
                if not line:
                    break
                yield line
        finally:
            connection.close()

    @staticmethod
    def _connect(scheme: str, host: str, port: int) -> http.client.HTTPConnection:
        if scheme == "https":
            return http.client.HTTPSConnection(host, port, timeout=_CONNECT_TIMEOUT_SECONDS)
        return http.client.HTTPConnection(host, port, timeout=_CONNECT_TIMEOUT_SECONDS)


def endpoint_url(base_url: str, api_style: str) -> str:
    """Join a configurable base URL with the provider's stream endpoint."""
    base = (base_url or "").strip()
    if not base:
        raise ChatError("Enter a base URL for this provider.")
    parts = urllib.parse.urlsplit(base)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ChatError("The base URL must start with http:// or https://.")
    trimmed = base.rstrip("/")
    if api_style == "anthropic":
        if trimmed.endswith("/messages"):
            return trimmed
        return trimmed + "/messages"
    if trimmed.endswith("/chat/completions"):
        return trimmed
    return trimmed + "/chat/completions"


def iter_openai_tokens(lines: Iterator[bytes]) -> Iterator[str]:
    """Yield text from an OpenAI-compatible server-sent event stream."""
    for raw in lines:
        data = _sse_data(raw)
        if data is None:
            continue
        if data == "[DONE]":
            return
        payload = _load_payload(data)
        if payload is None:
            continue
        error = _error_message(payload)
        if error:
            raise ChatError(error)
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            continue
        choice = choices[0]
        delta = choice.get("delta")
        if isinstance(delta, dict):
            text = _coerce_text(delta.get("content"))
            if text:
                yield text
            continue
        message = choice.get("message")
        if isinstance(message, dict):
            text = _coerce_text(message.get("content"))
            if text:
                yield text


def iter_anthropic_tokens(lines: Iterator[bytes]) -> Iterator[str]:
    """Yield text from an Anthropic messages server-sent event stream."""
    event_name = ""
    for raw in lines:
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            event_name = ""
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip()
            continue
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        payload = _load_payload(data)
        if payload is None:
            continue
        kind = payload.get("type") if isinstance(payload.get("type"), str) else event_name
        if kind == "error":
            raise ChatError(_error_message(payload) or "The provider returned an error.")
        if kind != "content_block_delta":
            continue
        delta = payload.get("delta")
        if isinstance(delta, dict) and isinstance(delta.get("text"), str) and delta["text"]:
            yield delta["text"]


def request_secret(request: ChatRequest) -> str:
    """Return the credential embedded in ``request``, if there is one."""
    for name, value in request.headers:
        lowered = name.lower()
        if lowered == "authorization":
            if value.lower().startswith("bearer "):
                return value[7:].strip()
            return value.strip()
        if lowered == "x-api-key":
            return value.strip()
    return ""


def redact_secrets(text: str, secrets: list[str]) -> str:
    """Replace credential strings so they cannot leak into the UI or logs."""
    redacted = text
    for secret in secrets:
        cleaned = secret.strip()
        if len(cleaned) < 6:
            continue
        redacted = redacted.replace(cleaned, "••••")
    return redacted


def _headers(preset: ProviderPreset, key: str) -> dict[str, str]:
    headers = {
        "Accept": "text/event-stream",
        "Content-Type": "application/json",
        "User-Agent": f"ZoomIDE/{__version__}",
    }
    cleaned = key.strip()
    if not cleaned:
        return headers
    if any(char in cleaned for char in "\r\n\x00") or not cleaned.isascii():
        raise ChatError("The API key contains characters the provider cannot accept.")
    if preset.api_style == "anthropic":
        headers["anthropic-version"] = ANTHROPIC_VERSION
        headers["x-api-key"] = cleaned
    else:
        headers["Authorization"] = f"Bearer {cleaned}"
    return headers


def _conversation(history: list[dict[str, str]]) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for item in history:
        role = item.get("role")
        content = item.get("content")
        if role not in {"user", "assistant"} or not isinstance(content, str):
            continue
        messages.append({"role": role, "content": content})
    return messages


def _sse_data(raw: bytes) -> str | None:
    line = raw.decode("utf-8", errors="replace").strip()
    if not line or line.startswith(":") or line.startswith("event:"):
        return None
    if not line.startswith("data:"):
        return None
    return line[5:].strip()


def _load_payload(data: str) -> dict[str, Any] | None:
    try:
        payload = json.loads(data)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        return payload
    return None


def _error_message(payload: Mapping[str, Any]) -> str:
    error = payload.get("error")
    if isinstance(error, str) and error.strip():
        return " ".join(error.split())
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str) and message.strip():
            return " ".join(message.split())
    message = payload.get("message")
    if isinstance(message, str) and message.strip():
        return " ".join(message.split())
    return ""


def _coerce_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


def _http_error(status: int, raw: bytes) -> str:
    message = ""
    text = raw.decode("utf-8", errors="replace").strip()
    if text:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            message = _error_message(payload)
        if not message and not text.lstrip().startswith("<") and len(text) < 240:
            message = " ".join(text.split())
    if not message:
        message = "The provider rejected the request."
    if len(message) > 280:
        message = message[:279] + "…"
    return f"HTTP {status}: {message}"


def _close_iterator(iterator: object) -> None:
    close = getattr(iterator, "close", None)
    if callable(close):
        close()
