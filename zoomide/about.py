"""About ZoomIDE dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from zoomide import __version__
from zoomide.branding import app_icon, render_svg
from zoomide.theme import SURFACE_CHROME, TEXT_BODY, TEXT_TITLE

_DESCRIPTION = "A zoomable, AI-first IDE."


class AboutDialog(QDialog):
    """Dark about box with the horizontal lockup, name, version, and one line."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("aboutZoomIDE")
        self.setWindowTitle("About ZoomIDE")
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setStyleSheet(
            f"""
            QDialog#aboutZoomIDE {{
                background-color: {SURFACE_CHROME};
            }}
            QLabel#aboutName {{
                color: {TEXT_TITLE};
                font-size: 16px;
                font-weight: 600;
                background: transparent;
            }}
            QLabel#aboutVersion, QLabel#aboutDescription {{
                color: {TEXT_BODY};
                font-size: 13px;
                background: transparent;
            }}
            """
        )

        logo = QLabel(self)
        logo.setObjectName("aboutLogo")
        logo.setPixmap(render_svg("logo.svg", 480))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        name = QLabel("ZoomIDE", self)
        name.setObjectName("aboutName")
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        version = QLabel(f"Version {__version__}", self)
        version.setObjectName("aboutVersion")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)

        description = QLabel(_DESCRIPTION, self)
        description.setObjectName("aboutDescription")
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)

        close = QPushButton("Close", self)
        close.setObjectName("aboutClose")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(close)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 28, 36, 22)
        layout.setSpacing(6)
        layout.addWidget(logo)
        layout.addSpacing(10)
        layout.addWidget(name)
        layout.addWidget(version)
        layout.addWidget(description)
        layout.addSpacing(12)
        layout.addLayout(buttons)
        self.setMinimumWidth(560)
        self.adjustSize()
