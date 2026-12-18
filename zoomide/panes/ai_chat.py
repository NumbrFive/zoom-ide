"""AI Context / Chat pane and provider settings dialog."""

from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QFont, QKeyEvent, QResizeEvent, QShowEvent, QTextDocument
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from zoomide.ai.client import ChatClient, ChatError, ChatTransport, redact_secrets
from zoomide.ai.markdown import render_markdown
from zoomide.ai.providers import PRESETS, get_preset
from zoomide.ai.settings import AISettings, ProviderSettings, load_settings, save_settings
from zoomide.ai.worker import ChatWorker
from zoomide.branding import app_icon
from zoomide.theme import (
    BLUE,
    BORDER,
    HAIRLINE,
    ORANGE,
    SURFACE_CHROME,
    SURFACE_PANE_DEEP,
    TEXT_BODY,
    TEXT_DISABLED,
    TEXT_MENU,
    TEXT_TITLE,
)

PANE_ID = "ai_context"
PANE_TITLE = "AI Context / Chat"

_ROLE_TITLES = {
    "user": "You",
    "assistant": "Assistant",
    "error": "Notice",
}


def _polish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ChatComposer(QPlainTextEdit):
    """Multi-line input. Enter sends; Shift+Enter inserts a newline."""

    submit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("aiComposer")
        self.setAccessibleName("Message")
        self.setPlaceholderText("Message…    Enter to send, Shift+Enter for a new line")
        self.setFixedHeight(76)
        self.setTabChangesFocus(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            modifiers = event.modifiers()
            shifted = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
            other = modifiers & (
                Qt.KeyboardModifier.ControlModifier
                | Qt.KeyboardModifier.AltModifier
                | Qt.KeyboardModifier.MetaModifier
            )
            if not shifted and not other:
                self.submit_requested.emit()
                event.accept()
                return
        super().keyPressEvent(event)


class _WrappingLabel(QLabel):
    """Rich-text label whose hint stays inside the pane and grows with the text."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        self.setMinimumWidth(0)
        self._fitting = False

    def sizeHint(self) -> QSize:
        width = 260
        height = self.heightForWidth(width)
        if height < 1:
            height = self.fontMetrics().lineSpacing() + 4
        return QSize(width, height)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.fontMetrics().lineSpacing() + 4)

    def set_html(self, markup: str) -> None:
        self.setText(markup if markup else "&nbsp;")
        self._refit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._refit()

    def _refit(self) -> None:
        if self._fitting:
            return
        width = self.width()
        if width < 40:
            return
        document = QTextDocument()
        document.setDefaultFont(self.font())
        document.setDocumentMargin(0)
        document.setHtml(self.text())
        document.setTextWidth(max(width - 2, 40))
        height = max(int(document.size().height()) + 6, self.fontMetrics().lineSpacing() + 2)
        if abs(self.minimumHeight() - height) <= 1 and abs(self.maximumHeight() - height) <= 1:
            return
        self._fitting = True
        try:
            self.setMinimumHeight(height)
            self.setMaximumHeight(height)
        finally:
            self._fitting = False


class MessageBlock(QFrame):
    """One user, assistant, or error entry in the transcript."""

    def __init__(self, role: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.role = role
        self.source = ""
        self.setObjectName(
            {"user": "aiMessageUser", "assistant": "aiMessageAssistant", "error": "aiMessageError"}[
                role
            ]
        )
        self.setProperty("role", role)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(4)

        role_label = QLabel(_ROLE_TITLES[role], self)
        role_label.setObjectName("aiMessageRole")
        role_label.setProperty("role", role)
        font = QFont(role_label.font())
        font.setWeight(QFont.Weight.DemiBold)
        font.setPointSize(max(font.pointSize() - 1, 8))
        role_label.setFont(font)
        layout.addWidget(role_label)

        self._body = _WrappingLabel(self)
        self._body.setObjectName("aiMessageBody")
        layout.addWidget(self._body)
        if text:
            self.set_source(text)
        else:
            self.set_pending()
        _polish(self)
        _polish(role_label)

    def set_pending(self) -> None:
        self.source = ""
        self._body.set_html(f'<span style="color: {TEXT_BODY};">…</span>')

    def set_source(self, text: str) -> None:
        self.source = text
        if self.role == "error":
            self._body.set_html(html.escape(text).replace("\n", "<br>"))
        else:
            self._body.set_html(render_markdown(text))

    def adjust(self) -> None:
        self._body._refit()


class AISettingsDialog(QDialog):
    """Choose a provider preset, model, base URL, and optional API key."""

    def __init__(self, settings: AISettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("aiSettingsDialog")
        self.setWindowTitle("AI Provider Settings")
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setMinimumWidth(540)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(_dialog_stylesheet())
        self._draft = settings.copy()
        self._shown_id = self._draft.preset().provider_id
        self._draft.active_provider = self._shown_id

        intro = QLabel(
            "Keys stay in your ZoomIDE config directory and are not written to the transcript.",
            self,
        )
        intro.setObjectName("aiSettingsIntro")
        intro.setWordWrap(True)

        self._provider = QComboBox(self)
        self._provider.setObjectName("aiProviderCombo")
        self._provider.setAccessibleName("Provider")
        for preset in PRESETS:
            self._provider.addItem(preset.label, preset.provider_id)

        self._model = QLineEdit(self)
        self._model.setObjectName("aiModelEdit")
        self._model.setAccessibleName("Model")
        self._model.setPlaceholderText("Model name")

        self._base_url = QLineEdit(self)
        self._base_url.setObjectName("aiBaseUrlEdit")
        self._base_url.setAccessibleName("Base URL")
        self._base_url.setPlaceholderText("https://host/v1")

        self._key = QLineEdit(self)
        self._key.setObjectName("aiKeyEdit")
        self._key.setAccessibleName("API key")
        self._key.setEchoMode(QLineEdit.EchoMode.Password)
        self._key.setPlaceholderText("Paste your API key")
        self._key.textChanged.connect(lambda: self._refresh_hint(self._shown_id))

        self._key_toggle = QPushButton("Show", self)
        self._key_toggle.setObjectName("aiKeyToggle")
        self._key_toggle.setAccessibleName("Show API key")
        self._key_toggle.setAutoDefault(False)
        self._key_toggle.clicked.connect(self._toggle_key)

        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(8)
        key_row.addWidget(self._key, 1)
        key_row.addWidget(self._key_toggle, 0)

        self._hint = QLabel(self)
        self._hint.setObjectName("aiKeyHint")
        self._hint.setWordWrap(True)

        self._error = QLabel(self)
        self._error.setObjectName("aiSettingsError")
        self._error.setWordWrap(True)
        self._error.hide()

        self._cancel = QPushButton("Cancel", self)
        self._cancel.setObjectName("aiSettingsCancel")
        self._cancel.setAutoDefault(False)
        self._cancel.clicked.connect(self.reject)

        self._save = QPushButton("Save", self)
        self._save.setObjectName("aiSettingsSave")
        self._save.setDefault(True)
        self._save.clicked.connect(self._on_save)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addStretch(1)
        buttons.addWidget(self._cancel)
        buttons.addWidget(self._save)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(6)
        layout.addWidget(intro)
        layout.addSpacing(8)
        layout.addWidget(self._label("Provider"))
        layout.addWidget(self._provider)
        layout.addSpacing(8)
        layout.addWidget(self._label("Model"))
        layout.addWidget(self._model)
        layout.addSpacing(8)
        layout.addWidget(self._label("Base URL"))
        layout.addWidget(self._base_url)
        layout.addSpacing(8)
        layout.addWidget(self._label("API key"))
        layout.addLayout(key_row)
        layout.addWidget(self._hint)
        layout.addWidget(self._error)
        layout.addSpacing(8)
        layout.addLayout(buttons)

        self._provider.blockSignals(True)
        index = self._provider.findData(self._shown_id)
        self._provider.setCurrentIndex(max(index, 0))
        self._provider.blockSignals(False)
        self._provider.currentIndexChanged.connect(self._on_provider_changed)
        self._read_draft(self._shown_id)

    def collect(self) -> AISettings:
        """Return the dialog's current draft, including the selected provider."""
        return self._normalized()

    def _label(self, text: str) -> QLabel:
        label = QLabel(text, self)
        label.setObjectName("aiSettingsLabel")
        return label

    def _on_provider_changed(self) -> None:
        new_id = str(self._provider.currentData())
        if new_id == self._shown_id:
            return
        self._write_draft(self._shown_id)
        self._shown_id = new_id
        self._read_draft(new_id)

    def _write_draft(self, provider_id: str) -> None:
        self._draft._map()[provider_id] = ProviderSettings(
            model=self._model.text().strip(),
            base_url=self._base_url.text().strip(),
            api_key=self._key.text().strip(),
        )

    def _read_draft(self, provider_id: str) -> None:
        config = self._draft._map()[provider_id]
        for widget in (self._model, self._base_url, self._key):
            widget.blockSignals(True)
        self._model.setText(config.model)
        self._base_url.setText(config.base_url)
        self._key.setText(config.api_key)
        for widget in (self._model, self._base_url, self._key):
            widget.blockSignals(False)
        self._key.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_toggle.setText("Show")
        self._key_toggle.setAccessibleName("Show API key")
        self._refresh_hint(provider_id)

    def _refresh_hint(self, provider_id: str) -> None:
        preset = get_preset(provider_id)
        if not preset.requires_key and preset.provider_id == "ollama":
            text = "Ollama on this machine does not need an API key."
        elif not preset.requires_key:
            text = "Optional. Sent as a Bearer token only when a key is saved."
        elif not self._key.text().strip() and preset.env_var:
            text = f"Leave blank to use {preset.env_var} from the environment."
        else:
            text = "Stored for this provider with restricted file permissions."
        self._hint.setText(text)

    def _toggle_key(self) -> None:
        hidden = self._key.echoMode() == QLineEdit.EchoMode.Password
        self._key.setEchoMode(
            QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password
        )
        self._key_toggle.setText("Hide" if hidden else "Show")
        self._key_toggle.setAccessibleName("Hide API key" if hidden else "Show API key")

    def _normalized(self) -> AISettings:
        self._write_draft(self._shown_id)
        result = self._draft.copy()
        result.active_provider = self._shown_id
        providers = result._map()
        for preset in PRESETS:
            if preset.provider_id == result.active_provider:
                continue
            config = providers[preset.provider_id]
            if not config.model.strip():
                config.model = preset.default_model
            if not config.base_url.strip():
                config.base_url = preset.base_url
        return result

    def _on_save(self) -> None:
        self._write_draft(self._shown_id)
        draft = self._draft._map()[self._shown_id]
        error = _validate_fields(draft.model, draft.base_url)
        if error:
            self._error.setText(error)
            self._error.show()
            return
        self._draft = self._normalized()
        self._error.clear()
        self._error.hide()
        self.accept()


def _validate_fields(model: str, base_url: str) -> str:
    if not model.strip():
        return "Enter a model name."
    from urllib.parse import urlsplit

    parts = urlsplit(base_url.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return "Enter a base URL that starts with http:// or https://."
    return ""


def _dialog_stylesheet() -> str:
    return f"""
    QDialog#aiSettingsDialog {{
        background-color: {SURFACE_CHROME};
        color: {TEXT_MENU};
    }}
    QLabel#aiSettingsIntro, QLabel#aiKeyHint {{
        color: {TEXT_BODY};
        font-size: 12px;
        background: transparent;
    }}
    QLabel#aiSettingsLabel {{
        color: {TEXT_TITLE};
        font-size: 12px;
        font-weight: 600;
        background: transparent;
    }}
    QLabel#aiSettingsError {{
        color: {ORANGE};
        font-size: 12px;
        background: transparent;
    }}
    QLineEdit, QComboBox {{
        background-color: {SURFACE_PANE_DEEP};
        color: {TEXT_TITLE};
        border: 1px solid {BORDER};
        border-radius: 6px;
        padding: 6px 8px;
        selection-background-color: {BLUE};
        selection-color: {TEXT_TITLE};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {SURFACE_PANE_DEEP};
        color: {TEXT_MENU};
        border: 1px solid {BORDER};
        selection-background-color: {BLUE};
        selection-color: {TEXT_TITLE};
        outline: none;
    }}
    QPushButton {{
        background-color: {SURFACE_PANE_DEEP};
        color: {TEXT_MENU};
        border: 1px solid {BORDER};
        border-radius: 6px;
        padding: 6px 14px;
    }}
    QPushButton:hover {{
        border-color: {BLUE};
        color: {TEXT_TITLE};
    }}
    QPushButton:default {{
        border: 1px solid {ORANGE};
        color: {TEXT_TITLE};
    }}
    QLabel {{
        color: {TEXT_DISABLED};
    }}
    """


class AIChatPane(QFrame):
    """Top-left chat card: transcript, composer, and provider settings."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        settings: AISettings | None = None,
        transport: ChatTransport | None = None,
        settings_path: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.pane_id = PANE_ID
        self._settings_path = settings_path
        loaded = settings if settings is not None else load_settings(settings_path)
        self.client = ChatClient(loaded, transport=transport)
        self._blocks: list[MessageBlock] = []
        self._worker: ChatWorker | None = None
        self._generation = 0
        self._streaming = False
        self._assistant_block: MessageBlock | None = None
        self._assistant_text = ""
        self._empty_plain = ""
        self._focused_once = False
        self._stick_to_bottom = True
        self._pinning_scroll = False

        self.setObjectName(f"pane_{PANE_ID}")
        self.setProperty("shellPane", "card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName(PANE_TITLE)
        self.setAccessibleDescription("Chat with the model configured for this project.")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(200, 160)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.setSizeConstraint(QVBoxLayout.SizeConstraint.SetNoConstraint)
        root.addWidget(self._build_header())

        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("aiTranscript")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.viewport().setAutoFillBackground(False)

        self._content = QWidget()
        self._content.setObjectName("aiTranscriptContent")
        self._content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._transcript = QVBoxLayout(self._content)
        self._transcript.setContentsMargins(14, 12, 14, 12)
        self._transcript.setSpacing(10)

        self._empty = QLabel(self._content)
        self._empty.setObjectName("aiEmptyState")
        self._empty.setWordWrap(True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self._empty.setTextFormat(Qt.TextFormat.RichText)
        self._empty.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._empty.setMinimumWidth(0)
        self._transcript.addWidget(self._empty)
        self._transcript.addStretch(1)
        self._scroll.setWidget(self._content)
        bar = self._scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._on_scroll_range)
        bar.valueChanged.connect(self._on_scroll_value)
        root.addWidget(self._scroll, 1)

        hairline = QFrame(self)
        hairline.setObjectName("paneHairline")
        hairline.setFixedHeight(1)
        hairline.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        root.addWidget(hairline)
        root.addWidget(self._build_composer())

        self._refresh_chrome()
        self._sync_send_enabled()
        _polish(self)

    def sizeHint(self) -> QSize:
        return QSize(420, 360)

    def minimumSizeHint(self) -> QSize:
        return QSize(200, 160)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._focused_once:
            self._focused_once = True
            QTimer.singleShot(0, self.composer.setFocus)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.shutdown()
        super().closeEvent(event)

    def set_project_context(self, text: str) -> None:
        """Replace project or zoom context injected by a later pane."""
        self.client.set_project_context(text)

    @property
    def system_prompt(self) -> str:
        return self.client.system_prompt

    @system_prompt.setter
    def system_prompt(self, value: str) -> None:
        self.client.system_prompt = value

    @property
    def is_streaming(self) -> bool:
        return self._streaming

    def messages(self) -> list[tuple[str, str]]:
        return [(block.role, block.source) for block in self._blocks]

    def plain_transcript(self) -> str:
        return "\n".join(block.source for block in self._blocks if block.source)

    def empty_plain(self) -> str:
        return self._empty_plain

    def shutdown(self) -> None:
        """Stop any in-flight stream. Safe to call more than once."""
        self._generation += 1
        self._cancel_worker(wait=True)
        self._streaming = False
        self._assistant_block = None
        self._assistant_text = ""
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()
        if self.send_button is not None:
            self._set_streaming_ui(False)

    def new_chat(self) -> None:
        """Drop the transcript and history. Project context is kept."""
        self._generation += 1
        self._cancel_worker(wait=True)
        self._streaming = False
        self._assistant_block = None
        self._assistant_text = ""
        self.client.reset_history()
        self._clear_messages()
        self.composer.clear()
        self._set_streaming_ui(False)
        self._refresh_empty()
        self._set_status("Ready")

    def open_settings(self) -> None:
        self.create_settings_dialog().exec()

    def create_settings_dialog(self) -> AISettingsDialog:
        parent = self.window()
        dialog = AISettingsDialog(self.client.settings, parent if isinstance(parent, QWidget) else self)
        dialog.accepted.connect(lambda dialog=dialog: self.apply_settings(dialog.collect()))
        return dialog

    def apply_settings(self, settings: AISettings) -> None:
        self.client.settings = settings.copy()
        try:
            save_settings(self.client.settings, self._settings_path)
        except OSError:
            self._set_status("Could not save AI settings")
        else:
            self._set_status("AI provider settings saved")
        self._refresh_chrome()

    def _build_header(self) -> QWidget:
        header = QWidget(self)
        header.setObjectName("paneHeaderBlock")
        header.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer = QVBoxLayout(header)
        outer.setContentsMargins(16, 14, 12, 0)
        outer.setSpacing(12)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        accent = QFrame(header)
        accent.setObjectName("paneAccent")
        accent.setProperty("accent", "blue")
        accent.setFixedSize(8, 8)
        accent.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        title = QLabel(PANE_TITLE, header)
        title.setObjectName("paneHeader")
        title.setMinimumWidth(0)
        font = QFont(title.font())
        font.setWeight(QFont.Weight.DemiBold)
        title.setFont(font)

        self.provider_pill = QLabel(header)
        self.provider_pill.setObjectName("aiProviderPill")
        self.provider_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.provider_pill.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        self.new_chat_button = QPushButton("New Chat", header)
        self.new_chat_button.setObjectName("aiNewChatButton")
        self.new_chat_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_chat_button.setStatusTip("Clear this conversation")
        self.new_chat_button.clicked.connect(self.new_chat)

        self.settings_button = QPushButton("Settings", header)
        self.settings_button.setObjectName("aiSettingsButton")
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setStatusTip("Choose the provider, model, and API key")
        self.settings_button.clicked.connect(self.open_settings)

        row.addWidget(accent, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        row.addWidget(self.provider_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.new_chat_button, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(row)

        hairline = QFrame(header)
        hairline.setObjectName("paneHairline")
        hairline.setFixedHeight(1)
        hairline.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer.addWidget(hairline)
        _polish(accent)
        return header

    def _build_composer(self) -> QWidget:
        host = QWidget(self)
        host.setObjectName("aiComposerBar")
        host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        row = QHBoxLayout(host)
        row.setContentsMargins(14, 10, 14, 14)
        row.setSpacing(10)
        self.composer = ChatComposer(host)
        self.composer.submit_requested.connect(self._send)
        self.composer.textChanged.connect(self._sync_send_enabled)
        self.send_button = QPushButton("Send", host)
        self.send_button.setObjectName("aiSendButton")
        self.send_button.setAccessibleName("Send")
        self.send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_button.setMinimumWidth(84)
        self.send_button.clicked.connect(self._on_send_clicked)
        row.addWidget(self.composer, 1)
        row.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignBottom)
        return host

    def _send(self) -> None:
        text = self.composer.toPlainText().strip()
        if not text or self._streaming:
            return
        try:
            self.client.ensure_ready()
        except ChatError as exc:
            self._show_error(str(exc))
            return
        self._append_message("user", text)
        self.client.add_user_message(text)
        try:
            request = self.client.build_request()
        except ChatError as exc:
            self.client.history.pop()
            self._remove_block(self._blocks[-1])
            self._show_error(str(exc))
            return
        self._assistant_text = ""
        self._assistant_block = self._append_message("assistant", "")
        generation = self._generation
        worker = ChatWorker(self.client, request)
        worker.token_received.connect(lambda token, g=generation: self._on_token(g, token))
        worker.response_finished.connect(lambda g=generation: self._on_finished(g))
        worker.error_occurred.connect(lambda message, g=generation: self._on_error(g, message))
        worker.finished.connect(lambda w=worker: self._reap_worker(w))
        self._worker = worker
        self._set_streaming_ui(True)
        self.composer.clear()
        self._set_status("Waiting for the model…")
        self._stick_to_bottom = True
        self._scroll_to_end()
        worker.start()

    def _on_send_clicked(self) -> None:
        if self._streaming:
            self._stop()
        else:
            self._send()

    def _stop(self) -> None:
        worker = self._worker
        if worker is not None:
            worker.cancel()
        self._set_status("Stopping…")

    def _on_token(self, generation: int, token: str) -> None:
        if generation != self._generation or self._assistant_block is None:
            return
        self._assistant_text += token
        self._assistant_block.set_source(self._assistant_text)
        self._scroll_to_end()

    def _on_finished(self, generation: int) -> None:
        if generation != self._generation:
            return
        if self._assistant_text:
            self.client.add_assistant_message(self._assistant_text)
        elif self._assistant_block is not None:
            self._remove_block(self._assistant_block)
        self._assistant_block = None
        self._assistant_text = ""
        self._streaming = False
        self._set_streaming_ui(False)
        self._set_status("Ready")
        self._scroll_to_end()

    def _on_error(self, generation: int, message: str) -> None:
        if generation != self._generation:
            return
        if self._assistant_text:
            self.client.add_assistant_message(self._assistant_text)
        elif self._assistant_block is not None:
            self._remove_block(self._assistant_block)
        self._assistant_block = None
        self._assistant_text = ""
        self._streaming = False
        self._set_streaming_ui(False)
        self._show_error(message)

    def _show_error(self, message: str) -> None:
        safe = redact_secrets(message, [self.client.settings.effective_api_key()])
        self._append_message("error", safe)
        self._scroll_to_end()
        self._set_status(safe)

    def _append_message(self, role: str, text: str) -> MessageBlock:
        block = MessageBlock(role, text, self._content)
        insert_at = max(self._transcript.count() - 1, 0)
        self._transcript.insertWidget(insert_at, block)
        self._blocks.append(block)
        self._refresh_empty()
        return block

    def _remove_block(self, block: MessageBlock) -> None:
        if block in self._blocks:
            self._blocks.remove(block)
        self._transcript.removeWidget(block)
        block.hide()
        block.deleteLater()
        if self._assistant_block is block:
            self._assistant_block = None
        self._refresh_empty()

    def _clear_messages(self) -> None:
        for block in list(self._blocks):
            self._remove_block(block)
        self._blocks.clear()
        self._refresh_empty()

    def _cancel_worker(self, *, wait: bool) -> None:
        worker = self._worker
        if worker is None:
            return
        worker.cancel()
        if wait and worker.isRunning():
            worker.wait(5000)

    def _reap_worker(self, worker: ChatWorker) -> None:
        if self._worker is worker:
            self._worker = None
        worker.deleteLater()

    def _set_streaming_ui(self, streaming: bool) -> None:
        self._streaming = streaming
        self.send_button.setText("Stop" if streaming else "Send")
        self.send_button.setAccessibleName("Stop" if streaming else "Send")
        self.send_button.setProperty("streaming", streaming)
        _polish(self.send_button)
        self._sync_send_enabled()

    def _sync_send_enabled(self) -> None:
        if self._streaming:
            self.send_button.setEnabled(True)
            return
        self.send_button.setEnabled(bool(self.composer.toPlainText().strip()))

    def _refresh_chrome(self) -> None:
        self._refresh_pill()
        self._refresh_empty()

    def _refresh_pill(self) -> None:
        settings = self.client.settings
        preset = settings.preset()
        model = settings.active().model.strip() or preset.default_model
        self.provider_pill.setText(f"{preset.short_label} · {model}")
        self.provider_pill.setToolTip(f"{preset.label}\n{model}")

    def _refresh_empty(self) -> None:
        plain, markup = self._empty_markup()
        self._empty_plain = plain
        self._empty.setText(markup)
        self._empty.setVisible(not self._blocks)

    def _empty_markup(self) -> tuple[str, str]:
        settings = self.client.settings
        preset = settings.preset()
        model = settings.active().model.strip() or preset.default_model
        if settings.has_credentials():
            detail = (
                "Ask about the open project, or paste code to discuss."
                if preset.requires_key
                else "No API key is required for this provider."
            )
            title = "Ready"
            plain = f"Ready · {preset.label} · {model}\n{detail}"
            body = f"{preset.label} · {model}. {detail}"
        else:
            title = "API key needed"
            plain = (
                f"Add an API key for {preset.label} to start chatting.\n"
                "Open Settings, or choose Tools → AI Provider Settings…"
            )
            body = plain.replace("\n", " ")
        markup = (
            f'<div style="color: {TEXT_TITLE}; font-size: 14px;">{html.escape(title)}</div>'
            f'<div style="color: {TEXT_BODY}; font-size: 13px;">{html.escape(body)}</div>'
        )
        return plain, markup

    def _scroll_to_end(self) -> None:
        for block in self._blocks:
            block.adjust()
        self._pin_scroll()
        QTimer.singleShot(0, self._pin_scroll)

    def _on_scroll_range(self, _minimum: int, _maximum: int) -> None:
        if self._stick_to_bottom and not self._pinning_scroll:
            QTimer.singleShot(0, self._pin_scroll)

    def _on_scroll_value(self, value: int) -> None:
        if self._pinning_scroll:
            return
        bar = self._scroll.verticalScrollBar()
        self._stick_to_bottom = value >= bar.maximum() - 4

    def _pin_scroll(self) -> None:
        if not self._stick_to_bottom:
            return
        for block in self._blocks:
            block.adjust()
        bar = self._scroll.verticalScrollBar()
        self._pinning_scroll = True
        bar.setValue(bar.maximum())
        self._pinning_scroll = False

    def _set_status(self, message: str) -> None:
        window = self.window()
        if isinstance(window, QMainWindow) and window is not self:
            safe = redact_secrets(message, [self.client.settings.effective_api_key()])
            window.statusBar().showMessage(safe)
