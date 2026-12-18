"""Offscreen tests for AI settings, streaming chat, and the chat pane.

HTTP is mocked. These tests do not open a socket.

    QT_QPA_PLATFORM=offscreen python -m unittest tests.test_ai_chat
"""

from __future__ import annotations

import json
import logging
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QWidget,
)

from zoomide.ai.client import (
    ChatClient,
    ChatError,
    ChatRequest,
    HttpTransport,
    iter_anthropic_tokens,
    iter_openai_tokens,
)
from zoomide.ai.markdown import render_markdown
from zoomide.ai.settings import (
    AISettings,
    config_dir,
    load_settings,
    save_settings,
    settings_path,
)
from zoomide.ai.worker import ChatWorker
from zoomide.app import create_application
from zoomide.main_window import MainWindow
from zoomide.panes.ai_chat import AIChatPane, AISettingsDialog


SECRET = "xai-test-key-123456"
ENV_SECRET = "env-secret-key-999999"


def wait_until(predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QTest.qWait(15)
        if predicate():
            return
    raise AssertionError("timed out")


def assert_hides_secret(testcase: unittest.TestCase, widget: QWidget, secret: str) -> None:
    blobs = [
        widget.windowTitle(),
        widget.toolTip(),
        widget.statusTip(),
        widget.accessibleName(),
        widget.accessibleDescription(),
    ]
    for child in widget.findChildren(QWidget):
        blobs.extend(
            [
                child.toolTip(),
                child.statusTip(),
                child.accessibleName(),
                child.accessibleDescription(),
            ]
        )
        if isinstance(child, QLabel):
            blobs.append(child.text())
        if isinstance(child, QLineEdit) and child.echoMode() != QLineEdit.EchoMode.Password:
            blobs.append(child.text())
            blobs.append(child.placeholderText())
        if isinstance(child, QPlainTextEdit):
            blobs.append(child.toPlainText())
            blobs.append(child.placeholderText())
    window = widget.window()
    if isinstance(window, QMainWindow):
        blobs.append(window.statusBar().currentMessage())
    combined = "\n".join(blobs)
    testcase.assertNotIn(secret, combined)


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(self.format(record))


class CaptureTransport:
    def __init__(self, lines: list[bytes] | None = None) -> None:
        self.lines = list(lines or [b"data: [DONE]\n"])
        self.requests: list[ChatRequest] = []

    def iter_lines(self, request: ChatRequest, cancel: threading.Event):
        self.requests.append(request)
        for line in self.lines:
            if cancel.is_set():
                return
            yield line


class GateTransport:
    """Yields one SSE chunk, then waits until cancel or release."""

    def __init__(self) -> None:
        self.requests: list[ChatRequest] = []
        self.started = threading.Event()
        self.released = threading.Event()
        self.saw_cancel = threading.Event()

    def iter_lines(self, request: ChatRequest, cancel: threading.Event):
        self.requests.append(request)
        self.started.set()
        yield b'data: {"choices":[{"delta":{"content":"Alpha"}}]}\n'
        while not cancel.is_set() and not self.released.is_set():
            time.sleep(0.01)
        if cancel.is_set():
            self.saw_cancel.set()
            return
        yield b'data: {"choices":[{"delta":{"content":"Beta"}}]}\n'
        yield b"data: [DONE]\n"


class BoomTransport:
    def __init__(self, exc: BaseException) -> None:
        self.exc = exc
        self.calls = 0

    def iter_lines(self, request: ChatRequest, cancel: threading.Event):
        self.calls += 1
        if False:
            yield b""
        raise self.exc


class FakeSock:
    def __init__(self) -> None:
        self.timeout = None

    def settimeout(self, value: float) -> None:
        self.timeout = value


class FakeResponse:
    def __init__(self, status: int, lines: list[bytes] | None = None, body: bytes = b"") -> None:
        self.status = status
        self._lines = list(lines or [])
        self._body = body
        self.cancel: threading.Event | None = None

    def read(self, _limit: int) -> bytes:
        return self._body

    def readline(self) -> bytes:
        if not self._lines:
            return b""
        line = self._lines.pop(0)
        if self.cancel is not None and not self._lines:
            self.cancel.set()
        return line


class FakeConn:
    instances: list[FakeConn] = []

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs
        self.closed = False
        self.sock = FakeSock()
        self.method = ""
        self.url = ""
        self.body = b""
        self.headers: dict[str, str] = {}
        FakeConn.instances.append(self)

    def request(self, method, url, body=None, headers=None, **kwargs) -> None:
        self.method = method
        self.url = url
        self.body = body or b""
        self.headers = dict(headers or {})

    def getresponse(self) -> FakeResponse:
        return FakeConn.response

    def close(self) -> None:
        self.closed = True


FakeConn.response = FakeResponse(200)


class SettingsTests(unittest.TestCase):
    def test_config_dir_uses_xdg_then_home(self) -> None:
        self.assertEqual(
            config_dir({"XDG_CONFIG_HOME": "/tmp/zoomide-xdg"}),
            Path("/tmp/zoomide-xdg") / "zoomide",
        )
        self.assertEqual(
            config_dir({}),
            Path.home() / ".config" / "zoomide",
        )
        self.assertEqual(
            config_dir({"XDG_CONFIG_HOME": "  "}, home=Path("/home/tester")),
            Path("/home/tester/.config/zoomide"),
        )
        self.assertEqual(
            settings_path({"XDG_CONFIG_HOME": "/tmp/zoomide-xdg"}).name,
            "settings.json",
        )

    def test_round_trip_permissions_and_repr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "zoomide" / "settings.json"
            settings = AISettings(active_provider="openai")
            settings.active().model = "gpt-test"
            settings.active().base_url = "https://example.test/v1"
            settings.active().api_key = SECRET
            old = os.umask(0)
            try:
                save_settings(settings, path)
            finally:
                os.umask(old)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
            loaded = load_settings(path)
            self.assertEqual(loaded.active_provider, "openai")
            self.assertEqual(loaded.active().model, "gpt-test")
            self.assertEqual(loaded.active().base_url, "https://example.test/v1")
            self.assertEqual(loaded.active().api_key, SECRET)
            self.assertNotIn(SECRET, repr(loaded))
            self.assertNotIn(SECRET, repr(loaded.active()))
            self.assertIn(SECRET, path.read_text(encoding="utf-8"))

            os.chmod(path.parent, 0o755)
            old = os.umask(0o077)
            try:
                save_settings(loaded, path)
            finally:
                os.umask(old)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)

    def test_missing_and_corrupt_files_use_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.json"
            loaded = load_settings(missing)
            self.assertEqual(loaded.active_provider, "xai")
            self.assertEqual(loaded.active().model, "grok-4")
            self.assertFalse(loaded.active().api_key)
            broken = Path(tmp) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            self.assertEqual(load_settings(broken).active_provider, "xai")

    def test_env_fallback_does_not_overwrite_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save_settings(AISettings(), path)
            environ = {"XAI_API_KEY": ENV_SECRET, "OPENAI_API_KEY": "other-secret-key"}
            loaded = load_settings(path)
            self.assertEqual(loaded.effective_api_key(environ), ENV_SECRET)
            self.assertEqual(loaded.active().api_key, "")
            self.assertNotIn(ENV_SECRET, path.read_text(encoding="utf-8"))
            loaded.active().api_key = SECRET
            self.assertEqual(loaded.effective_api_key(environ), SECRET)
            openai = AISettings(active_provider="openai")
            self.assertEqual(openai.effective_api_key(environ), "other-secret-key")
            anthropic = AISettings(active_provider="anthropic")
            self.assertEqual(anthropic.effective_api_key({"ANTHROPIC_API_KEY": ENV_SECRET}), ENV_SECRET)
            self.assertTrue(AISettings(active_provider="ollama").has_credentials({}))
            self.assertFalse(AISettings().has_credentials({}))

    def test_keys_are_not_logged(self) -> None:
        handler = ListHandler()
        root = logging.getLogger()
        root.addHandler(handler)
        previous = root.level
        root.setLevel(logging.DEBUG)
        try:
            settings = AISettings()
            settings.active().api_key = SECRET
            client = ChatClient(settings, transport=CaptureTransport())
            client.add_user_message("hello")
            request = client.build_request()
            list(client.stream_request(request, threading.Event()))
            blob = "\n".join(handler.messages) + repr(request) + repr(settings)
            self.assertNotIn(SECRET, blob)
            self.assertIn("Bearer " + SECRET, request.header_map()["Authorization"])
        finally:
            root.removeHandler(handler)
            root.setLevel(previous)


class ClientTests(unittest.TestCase):
    def test_xai_and_custom_request_shapes(self) -> None:
        settings = AISettings()
        settings.active().api_key = SECRET
        client = ChatClient(settings, transport=CaptureTransport())
        client.add_user_message("Hi")
        client.system_prompt = "Be brief."
        client.set_project_context("zoom: function main")
        request = client.build_request()
        self.assertEqual(request.url, "https://api.x.ai/v1/chat/completions")
        self.assertEqual(request.api_style, "openai")
        body = json.loads(request.payload)
        self.assertTrue(body["stream"])
        self.assertEqual(body["model"], "grok-4")
        self.assertEqual(body["messages"][0]["role"], "system")
        self.assertIn("Be brief.", body["messages"][0]["content"])
        self.assertIn("Active project context", body["messages"][0]["content"])
        self.assertIn("function main", body["messages"][0]["content"])
        self.assertEqual(body["messages"][-1], {"role": "user", "content": "Hi"})
        self.assertNotIn(SECRET, repr(request))

        custom = AISettings(active_provider="custom")
        custom.active().base_url = "http://example.test/v1/"
        custom.active().model = "local-model"
        bare = ChatClient(custom, transport=CaptureTransport())
        bare.add_user_message("ping")
        bare_request = bare.build_request()
        self.assertEqual(bare_request.url, "http://example.test/v1/chat/completions")
        self.assertNotIn("Authorization", bare_request.header_map())
        custom.active().api_key = "custom-key-123456"
        custom_client = ChatClient(custom, transport=CaptureTransport())
        custom_client.add_user_message("ping")
        authed = custom_client.build_request()
        self.assertEqual(authed.header_map()["Authorization"], "Bearer custom-key-123456")

    def test_ollama_has_no_key_header(self) -> None:
        settings = AISettings(active_provider="ollama")
        client = ChatClient(settings, transport=CaptureTransport())
        client.add_user_message("hi")
        request = client.build_request()
        self.assertEqual(request.url, "http://localhost:11434/v1/chat/completions")
        self.assertNotIn("Authorization", request.header_map())
        self.assertNotIn("x-api-key", request.header_map())

    def test_anthropic_stream_and_headers(self) -> None:
        settings = AISettings(active_provider="anthropic")
        settings.active().api_key = "anthropic-test-key-123"
        lines = [
            b"event: content_block_delta\n",
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hi"}}\n',
            b"\n",
            b"event: message_stop\n",
            b'data: {"type":"message_stop"}\n',
        ]
        client = ChatClient(settings, transport=CaptureTransport(lines))
        client.add_user_message("Hello")
        request = client.build_request()
        self.assertEqual(request.url, "https://api.anthropic.com/v1/messages")
        headers = request.header_map()
        self.assertEqual(headers["x-api-key"], "anthropic-test-key-123")
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertNotIn("Authorization", headers)
        body = json.loads(request.payload)
        self.assertEqual(body["max_tokens"], 4096)
        self.assertTrue(body["stream"])
        self.assertNotIn("system", [item["role"] for item in body["messages"]])
        self.assertIn("ZoomIDE", body["system"])
        self.assertEqual(list(client.stream_request(request, threading.Event())), ["Hi"])
        self.assertNotIn("anthropic-test-key-123", repr(request))

    def test_openai_parser_and_injected_key(self) -> None:
        lines = [
            b": keep-alive\n",
            b'data: {"choices":[{"delta":{"content":"Hel"}}]}\n',
            b"\n",
            b'data: {"choices":[{"delta":{"content":"lo"}}]}\n',
            b"data: [DONE]\n",
        ]
        self.assertEqual(list(iter_openai_tokens(iter(lines))), ["Hel", "lo"])
        error_lines = [b'data: {"error":{"message":"nope"}}\n']
        with self.assertRaises(ChatError):
            list(iter_openai_tokens(iter(error_lines)))

        settings = AISettings()
        settings.active().api_key = "bad\nkey-value"
        client = ChatClient(settings, transport=CaptureTransport())
        client.add_user_message("hi")
        with self.assertRaises(ChatError) as caught:
            client.build_request()
        self.assertNotIn("bad", str(caught.exception))
        self.assertNotIn("\n", str(caught.exception))

    def test_http_transport_streams_and_redacts_without_a_socket(self) -> None:
        secret = SECRET
        settings = AISettings()
        settings.active().api_key = secret
        client = ChatClient(settings, transport=HttpTransport())
        client.add_user_message("hi")
        request = client.build_request()
        FakeConn.instances = []
        FakeConn.response = FakeResponse(
            200,
            lines=[
                b'data: {"choices":[{"delta":{"content":"Zy"}}]}\n',
                b'data: {"choices":[{"delta":{"content":"x"}}]}\n',
                b"data: [DONE]\n",
            ],
        )
        with patch("zoomide.ai.client.http.client.HTTPSConnection", FakeConn):
            tokens = list(client.stream_request(request, threading.Event()))
        self.assertEqual(tokens, ["Zy", "x"])
        self.assertEqual(FakeConn.instances[-1].url, "/v1/chat/completions")
        self.assertTrue(FakeConn.instances[-1].closed)
        self.assertIn(secret, FakeConn.instances[-1].headers["Authorization"])

        cancel = threading.Event()
        FakeConn.response = FakeResponse(
            200,
            lines=[
                b'data: {"choices":[{"delta":{"content":"Zy"}}]}\n',
                b'data: {"choices":[{"delta":{"content":"MORE"}}]}\n',
            ],
        )
        FakeConn.response.cancel = cancel
        with patch("zoomide.ai.client.http.client.HTTPSConnection", FakeConn):
            stopped = list(client.stream_request(request, cancel))
        self.assertEqual(stopped, ["Zy"])

        FakeConn.response = FakeResponse(
            401,
            body=json.dumps({"error": {"message": f"bad key {secret}"}}).encode(),
        )
        with patch("zoomide.ai.client.http.client.HTTPSConnection", FakeConn):
            with self.assertRaises(ChatError) as caught:
                list(client.stream_request(request, threading.Event()))
        self.assertNotIn(secret, str(caught.exception))
        self.assertIn("••••", str(caught.exception))
        self.assertIn("401", str(caught.exception))

    def test_anthropic_delta_helper(self) -> None:
        lines = [
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"A"}}\n',
            b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"B"}}\n',
        ]
        self.assertEqual(list(iter_anthropic_tokens(iter(lines))), ["A", "B"])


class MarkdownTests(unittest.TestCase):
    def test_emphasis_code_and_escaping(self) -> None:
        rendered = render_markdown("See **bold** and `a<b>` today.")
        self.assertIn("<b>bold</b>", rendered)
        self.assertIn("a&lt;b&gt;", rendered)
        self.assertNotIn("<b>", rendered.replace("<b>bold</b>", ""))
        fenced = render_markdown("```python\nprint(1)\n```")
        self.assertIn("print(1)", fenced)
        self.assertIn("python", fenced)
        self.assertNotIn("```", fenced)
        open_fence = render_markdown("```\nstill going")
        self.assertIn("still going", open_fence)
        self.assertNotIn("```", open_fence)
        bullets = render_markdown("- one\n- two")
        self.assertIn("<li>", bullets)
        self.assertIn("one", bullets)


class ChatPaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls._env = patch.dict(
            os.environ,
            {
                "XDG_CONFIG_HOME": cls._tmp.name,
                "XAI_API_KEY": "",
                "OPENAI_API_KEY": "",
                "ANTHROPIC_API_KEY": "",
            },
            clear=False,
        )
        cls._env.start()
        cls.app = create_application(["zoomide-ai-test"])
        cls.app.setQuitOnLastWindowClosed(False)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._env.stop()
        cls._tmp.cleanup()

    def setUp(self) -> None:
        self._panes: list[AIChatPane] = []
        self._windows: list[MainWindow] = []

    def tearDown(self) -> None:
        for pane in self._panes:
            pane.shutdown()
            pane.close()
        for window in self._windows:
            window.close()
        self.app.processEvents()

    def _track(self, pane: AIChatPane) -> AIChatPane:
        self._panes.append(pane)
        pane.resize(640, 480)
        pane.show()
        self.app.processEvents()
        return pane

    def _ready(self, transport, provider: str = "xai") -> AIChatPane:
        settings = AISettings(active_provider=provider)
        if settings.preset().requires_key:
            settings.active().api_key = SECRET
        return self._track(AIChatPane(settings=settings, transport=transport))

    def test_missing_key_is_inline_and_keeps_the_draft(self) -> None:
        transport = BoomTransport(AssertionError("network"))
        pane = self._track(AIChatPane(settings=AISettings(), transport=transport))
        pane.composer.setPlainText("hello there")
        pane.send_button.click()
        self.app.processEvents()
        self.assertEqual(transport.calls, 0)
        self.assertIn("API key", pane.plain_transcript())
        self.assertIn("Grok", pane.plain_transcript())
        self.assertEqual(pane.composer.toPlainText(), "hello there")
        self.assertFalse(pane.is_streaming)
        self.assertEqual(pane.messages()[0][0], "error")

    def test_streaming_tokens_land_in_the_transcript(self) -> None:
        lines = [
            b'data: {"choices":[{"delta":{"content":"Hel"}}]}\n',
            b'data: {"choices":[{"delta":{"content":"lo"}}]}\n',
            b"data: [DONE]\n",
        ]
        transport = CaptureTransport(lines)
        pane = self._ready(transport)
        pane.composer.setPlainText("Say hello")
        self.assertEqual(pane.send_button.text(), "Send")
        pane.send_button.click()
        wait_until(lambda: not pane.is_streaming and "Hello" in pane.plain_transcript())
        self.assertIn("Say hello", pane.plain_transcript())
        self.assertEqual(pane.messages()[0], ("user", "Say hello"))
        self.assertEqual(pane.messages()[1], ("assistant", "Hello"))
        self.assertEqual(pane.client.history[-1]["content"], "Hello")
        self.assertEqual(pane.send_button.text(), "Send")
        self.assertEqual(transport.requests[0].url, "https://api.x.ai/v1/chat/completions")
        assert_hides_secret(self, pane, SECRET)

    def test_enter_sends_and_shift_enter_inserts_a_newline(self) -> None:
        transport = CaptureTransport(
            [b'data: {"choices":[{"delta":{"content":"ok"}}]}\n', b"data: [DONE]\n"]
        )
        pane = self._ready(transport)
        pane.composer.setPlainText("line")
        QTest.keyClick(pane.composer, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.app.processEvents()
        self.assertIn("\n", pane.composer.toPlainText())
        self.assertFalse(pane.is_streaming)
        self.assertEqual(transport.requests, [])
        pane.composer.setPlainText("ping")
        QTest.keyClick(pane.composer, Qt.Key.Key_Return)
        wait_until(lambda: not pane.is_streaming and pane.messages())
        self.assertEqual(pane.messages()[0], ("user", "ping"))
        self.assertEqual(pane.composer.toPlainText(), "")

    def test_stop_cancels_the_stream(self) -> None:
        transport = GateTransport()
        pane = self._ready(transport)
        pane.composer.setPlainText("go")
        pane.send_button.click()
        wait_until(lambda: "Alpha" in pane.plain_transcript())
        self.assertTrue(pane.is_streaming)
        self.assertEqual(pane.send_button.text(), "Stop")
        pane.send_button.click()
        wait_until(lambda: not pane.is_streaming)
        self.assertTrue(transport.saw_cancel.is_set())
        self.assertIn("Alpha", pane.plain_transcript())
        self.assertNotIn("Beta", pane.plain_transcript())
        self.assertEqual(pane.send_button.text(), "Send")
        self.assertEqual(pane.client.history[-1], {"role": "assistant", "content": "Alpha"})

    def test_new_chat_resets_the_transcript_and_keeps_context(self) -> None:
        transport = CaptureTransport(
            [b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n', b"data: [DONE]\n"]
        )
        pane = self._ready(transport)
        pane.set_project_context("zoom: Canvas")
        pane.composer.setPlainText("first")
        pane.send_button.click()
        wait_until(lambda: any(role == "assistant" for role, _text in pane.messages()))
        pane.new_chat_button.click()
        self.app.processEvents()
        self.assertEqual(pane.messages(), [])
        self.assertEqual(pane.client.history, [])
        self.assertEqual(pane.client.project_context, "zoom: Canvas")
        self.assertTrue(pane.findChild(QLabel, "aiEmptyState").isVisible())
        self.assertIn("Ready", pane.empty_plain())
        pane.composer.setPlainText("second")
        pane.send_button.click()
        wait_until(lambda: len(transport.requests) == 2 and not pane.is_streaming)
        body = json.loads(transport.requests[-1].payload)
        roles = [item["content"] for item in body["messages"]]
        self.assertTrue(any("second" == item for item in roles))
        self.assertFalse(any("first" == item for item in roles))
        self.assertIn("zoom: Canvas", body["messages"][0]["content"])

    def test_streamed_reply_scrolls_to_the_bottom(self) -> None:
        chunk = "\n".join(f"line {index} of the reply" for index in range(40))
        payload = json.dumps({"choices": [{"delta": {"content": chunk}}]}).encode()
        transport = CaptureTransport([b"data: " + payload + b"\n", b"data: [DONE]\n"])
        pane = self._ready(transport)
        pane.resize(420, 280)
        self.app.processEvents()
        pane.composer.setPlainText("long")
        pane.send_button.click()
        bar = pane._scroll.verticalScrollBar()
        wait_until(
            lambda: (
                not pane.is_streaming
                and "line 39" in pane.plain_transcript()
                and bar.maximum() > 0
                and bar.value() == bar.maximum()
            )
        )

    def test_env_key_is_used_and_not_shown(self) -> None:
        transport = CaptureTransport([b"data: [DONE]\n"])
        pane = self._track(AIChatPane(settings=AISettings(), transport=transport))
        with patch.dict(os.environ, {"XAI_API_KEY": ENV_SECRET}):
            pane._refresh_empty()
            self.assertIn("Ready", pane.empty_plain())
            pane.composer.setPlainText("from env")
            pane.send_button.click()
            wait_until(lambda: transport.requests)
        self.assertEqual(
            transport.requests[0].header_map()["Authorization"],
            "Bearer " + ENV_SECRET,
        )
        assert_hides_secret(self, pane, ENV_SECRET)
        config = Path(self._tmp.name) / "zoomide" / "settings.json"
        if config.exists():
            self.assertNotIn(ENV_SECRET, config.read_text(encoding="utf-8"))

    def test_provider_error_and_unexpected_error_hide_the_key(self) -> None:
        leaking = self._ready(BoomTransport(ChatError(f"unauthorized {SECRET}")))
        leaking.composer.setPlainText("fail")
        leaking.send_button.click()
        wait_until(lambda: not leaking.is_streaming and leaking.plain_transcript())
        self.assertNotIn(SECRET, leaking.plain_transcript())
        self.assertIn("••••", leaking.plain_transcript())
        assert_hides_secret(self, leaking, SECRET)

        unexpected = self._ready(BoomTransport(RuntimeError(f"socket said {SECRET}")))
        unexpected.composer.setPlainText("fail")
        unexpected.send_button.click()
        wait_until(lambda: not unexpected.is_streaming and unexpected.plain_transcript())
        self.assertNotIn(SECRET, unexpected.plain_transcript())
        self.assertIn("failed", unexpected.plain_transcript().casefold())

    def test_settings_dialog_saves_and_masks_the_key(self) -> None:
        pane = self._track(AIChatPane(settings=AISettings(), transport=CaptureTransport()))
        dialog = pane.create_settings_dialog()
        self.assertEqual(dialog._provider.currentData(), "xai")
        ollama = dialog._provider.findData("ollama")
        dialog._provider.setCurrentIndex(ollama)
        self.assertEqual(dialog._model.text(), "llama3.2")
        self.assertIn("11434", dialog._base_url.text())
        self.assertIn("does not need", dialog._hint.text().casefold())
        dialog._provider.setCurrentIndex(dialog._provider.findData("xai"))
        dialog._model.setText("grok-4-fast")
        dialog._base_url.setText("https://api.x.ai/v1")
        dialog._key.setText(SECRET)
        self.assertEqual(dialog._key.echoMode(), QLineEdit.EchoMode.Password)
        dialog._key_toggle.click()
        self.assertEqual(dialog._key.echoMode(), QLineEdit.EchoMode.Normal)
        self.assertEqual(dialog._key_toggle.text(), "Hide")
        dialog._key_toggle.click()
        self.assertEqual(dialog._key.echoMode(), QLineEdit.EchoMode.Password)
        dialog._model.clear()
        dialog._save.click()
        self.assertTrue(dialog.isVisible() or dialog.result() != QDialog.DialogCode.Accepted)
        self.assertIn("model", dialog._error.text().casefold())
        dialog._model.setText("grok-4-fast")
        dialog._save.click()
        self.app.processEvents()
        self.assertEqual(pane.provider_pill.text(), "xAI · grok-4-fast")
        path = Path(self._tmp.name) / "zoomide" / "settings.json"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(load_settings(path).active().api_key, SECRET)
        self.assertEqual(load_settings(path).active().model, "grok-4-fast")
        assert_hides_secret(self, pane, SECRET)
        dialog.close()

    def test_worker_signals_and_tools_menu(self) -> None:
        settings = AISettings()
        settings.active().api_key = SECRET
        client = ChatClient(
            settings,
            transport=CaptureTransport(
                [b'data: {"choices":[{"delta":{"content":"Yo"}}]}\n', b"data: [DONE]\n"]
            ),
        )
        client.add_user_message("hi")
        request = client.build_request()
        worker = ChatWorker(client, request)
        tokens = QSignalSpy(worker.token_received)
        finished = QSignalSpy(worker.response_finished)
        errors = QSignalSpy(worker.error_occurred)
        worker.start()
        wait_until(lambda: not worker.isRunning() and finished.count() == 1)
        self.assertEqual([tokens.at(index)[0] for index in range(tokens.count())], ["Yo"])
        self.assertEqual(errors.count(), 0)
        worker.wait(1000)

        window = MainWindow()
        self._windows.append(window)
        window.show()
        self.app.processEvents()
        self.assertIsInstance(window.panes["ai_context"], AIChatPane)
        found: list[QDialog] = []

        def close_dialog() -> None:
            for widget in QApplication.topLevelWidgets():
                if widget.objectName() == "aiSettingsDialog":
                    found.append(widget)
                    widget.reject()

        QTimer.singleShot(0, close_dialog)
        QTimer.singleShot(2000, close_dialog)
        window.ai_settings_action.trigger()
        self.app.processEvents()
        self.assertTrue(found)
        self.assertEqual(found[0].windowTitle(), "AI Provider Settings")

    def test_replace_pane_keeps_the_chat_slot(self) -> None:
        window = MainWindow()
        self._windows.append(window)
        window.show()
        self.app.processEvents()
        original = window.panes["ai_context"]
        self.assertIsInstance(original, AIChatPane)
        replacement = QLabel("temporary")
        returned = window.replace_pane("ai_context", replacement)
        self.assertIs(returned, original)
        self.assertEqual(window.left_splitter.indexOf(replacement), 0)
        window.replace_pane("ai_context", original)
        self.assertIs(window.panes["ai_context"], original)
        self.assertEqual(window.left_splitter.indexOf(original), 0)


if __name__ == "__main__":
    unittest.main()
