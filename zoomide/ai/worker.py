"""Background chat worker.

Network reads stay off the Qt GUI thread. Tokens, completion, and errors
cross back as signals. ``cancel`` asks the transport to stop at the next
read poll.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QThread, Signal

from zoomide.ai.client import ChatClient, ChatError, ChatRequest, redact_secrets, request_secret


class ChatWorker(QThread):
    """Stream one prepared request and emit each text token."""

    token_received = Signal(str)
    response_finished = Signal()
    error_occurred = Signal(str)

    def __init__(self, client: ChatClient, request: ChatRequest) -> None:
        super().__init__()
        self._client = client
        self._request = request
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Ask the in-flight stream to stop. Safe to call from the UI thread."""
        self._cancel.set()

    def run(self) -> None:
        secret = request_secret(self._request)
        stream = self._client.stream_request(self._request, self._cancel)
        failed = False
        try:
            for token in stream:
                if self._cancel.is_set():
                    break
                if token:
                    self.token_received.emit(token)
        except ChatError as exc:
            failed = True
            if not self._cancel.is_set():
                message = redact_secrets(str(exc), [secret]).strip() or "The request failed."
                self.error_occurred.emit(message)
        except Exception:
            failed = True
            if not self._cancel.is_set():
                self.error_occurred.emit("The request failed before a response arrived.")
        finally:
            stream.close()
        if not failed or self._cancel.is_set():
            self.response_finished.emit()
