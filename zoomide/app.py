"""Application entry points for the ZoomIDE window."""

from __future__ import annotations

import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from zoomide.branding import app_icon
from zoomide.main_window import MainWindow
from zoomide.theme import FONT_FAMILIES, apply_theme


def create_application(argv: list[str] | None = None) -> QApplication:
    """Return the process QApplication, creating it on the first call."""
    qt_argv = list(sys.argv if argv is None else argv)
    if not qt_argv:
        qt_argv = ["zoomide"]
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        app = existing
    else:
        app = QApplication(qt_argv)
        app.setApplicationName("zoomide")
        app.setApplicationDisplayName("ZoomIDE")
        app.setOrganizationName("Number Five")
        font = QFont()
        font.setFamilies(list(FONT_FAMILIES))
        font.setPointSize(11)
        app.setFont(font)
    apply_theme(app)
    app.setWindowIcon(app_icon())
    return app


def main(argv: list[str] | None = None) -> int:
    """Show the ZoomIDE window and run the Qt event loop."""
    app = create_application(argv)
    window = MainWindow()
    window.show()
    return int(app.exec())


def run() -> None:
    """Entry point for the ``zoomide`` command and ``python -m zoomide``."""
    raise SystemExit(main())
