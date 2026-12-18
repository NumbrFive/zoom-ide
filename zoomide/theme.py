"""Dark shell theme for the ZoomIDE window.

Charcoal surfaces, cool blue for structure, and a muted orange used only as
a thin highlight. Retune a name in :data:`PALETTE` rather than a hex buried
in the stylesheet.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

# Surfaces
SURFACE_WINDOW = "#171b22"
SURFACE_CHROME = "#1e242e"
SURFACE_PANE = "#232a34"
SURFACE_HEADER = "#1a3352"

# Text
TEXT = "#d6dde6"
TEXT_STRONG = "#f0f4f8"
TEXT_DISABLED = "#727c8a"

# Cool blue: headers, borders, selection
BLUE_BORDER = "#3e6ca3"
BLUE_LINE = "#4e7eb8"
BLUE_SELECTION = "#2b4f7c"

# Warm orange: thin rules and the splitter hover only
ORANGE = "#d28a45"
ORANGE_PRESSED = "#b57238"

SPLITTER = "#465266"

PALETTE = MappingProxyType(
    {
        "surface_window": SURFACE_WINDOW,
        "surface_chrome": SURFACE_CHROME,
        "surface_pane": SURFACE_PANE,
        "surface_header": SURFACE_HEADER,
        "text": TEXT,
        "text_strong": TEXT_STRONG,
        "text_disabled": TEXT_DISABLED,
        "blue_border": BLUE_BORDER,
        "blue_line": BLUE_LINE,
        "blue_selection": BLUE_SELECTION,
        "orange": ORANGE,
        "orange_pressed": ORANGE_PRESSED,
        "splitter": SPLITTER,
    }
)


def build_stylesheet(colors: Mapping[str, str] = PALETTE) -> str:
    """Build the shell stylesheet from a palette mapping."""
    return f"""
QMainWindow, QWidget#workspace {{
    background-color: {colors["surface_window"]};
    color: {colors["text"]};
}}
QMenuBar {{
    background-color: {colors["surface_chrome"]};
    color: {colors["text"]};
    border-bottom: 1px solid {colors["blue_border"]};
    padding: 2px 4px;
    spacing: 2px;
}}
QMenuBar::item {{
    background: transparent;
    color: {colors["text"]};
    padding: 5px 10px;
    border-radius: 3px;
}}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background: {colors["blue_selection"]};
    color: {colors["text_strong"]};
}}
QMenu {{
    background-color: {colors["surface_chrome"]};
    color: {colors["text"]};
    border: 1px solid {colors["blue_border"]};
    padding: 4px 0;
}}
QMenu::item {{
    background: transparent;
    color: {colors["text"]};
    padding: 6px 28px 6px 16px;
}}
QMenu::item:selected {{
    background-color: {colors["blue_selection"]};
    color: {colors["text_strong"]};
}}
QMenu::item:disabled {{
    color: {colors["text_disabled"]};
    background: transparent;
}}
QMenu::separator {{
    height: 1px;
    background: {colors["blue_border"]};
    margin: 4px 10px;
}}
QStatusBar {{
    background-color: {colors["surface_chrome"]};
    color: {colors["text"]};
    border-top: 2px solid {colors["orange"]};
}}
QSplitter::handle {{
    background-color: {colors["splitter"]};
}}
QSplitter::handle:hover {{
    background-color: {colors["orange"]};
}}
QSplitter::handle:pressed {{
    background-color: {colors["orange_pressed"]};
}}
QSplitter::handle:horizontal {{
    width: 8px;
}}
QSplitter::handle:vertical {{
    height: 8px;
}}
QFrame[shellPane="placeholder"] {{
    background-color: {colors["surface_pane"]};
    border: 1px solid {colors["blue_border"]};
}}
QWidget#paneBodyHost {{
    background-color: {colors["surface_pane"]};
}}
QFrame#paneHeaderBar {{
    background-color: {colors["surface_header"]};
    border: none;
    border-top: 2px solid {colors["orange"]};
    border-left: 2px solid {colors["orange"]};
    border-bottom: 1px solid {colors["blue_line"]};
}}
QLabel#paneHeader {{
    background: transparent;
    color: {colors["text_strong"]};
    font-size: 13px;
    font-weight: bold;
}}
QLabel#paneBody {{
    background: transparent;
    color: {colors["text"]};
    font-size: 13px;
}}
QMessageBox {{
    background-color: {colors["surface_chrome"]};
}}
QMessageBox QLabel {{
    color: {colors["text"]};
    background: transparent;
}}
QPushButton {{
    background-color: {colors["surface_pane"]};
    color: {colors["text"]};
    border: 1px solid {colors["blue_border"]};
    border-radius: 3px;
    padding: 4px 14px;
}}
QPushButton:hover {{
    background-color: {colors["blue_selection"]};
    color: {colors["text_strong"]};
}}
QPushButton:default {{
    border: 1px solid {colors["orange"]};
}}
QToolTip {{
    background-color: {colors["surface_chrome"]};
    color: {colors["text"]};
    border: 1px solid {colors["blue_border"]};
}}
"""


SHELL_STYLESHEET = build_stylesheet()


def apply_theme(app: QApplication) -> None:
    """Apply the dark palette and stylesheet to the process application."""
    app.setStyle("Fusion")
    app.setPalette(_dark_palette())
    app.setStyleSheet(SHELL_STYLESHEET)


def _dark_palette() -> QPalette:
    palette = QPalette()
    window = QColor(SURFACE_WINDOW)
    chrome = QColor(SURFACE_CHROME)
    pane = QColor(SURFACE_PANE)
    text = QColor(TEXT)
    strong = QColor(TEXT_STRONG)
    disabled = QColor(TEXT_DISABLED)
    selection = QColor(BLUE_SELECTION)

    palette.setColor(QPalette.ColorRole.Window, window)
    palette.setColor(QPalette.ColorRole.WindowText, text)
    palette.setColor(QPalette.ColorRole.Base, pane)
    palette.setColor(QPalette.ColorRole.AlternateBase, chrome)
    palette.setColor(QPalette.ColorRole.Text, text)
    palette.setColor(QPalette.ColorRole.Button, chrome)
    palette.setColor(QPalette.ColorRole.ButtonText, text)
    palette.setColor(QPalette.ColorRole.Highlight, selection)
    palette.setColor(QPalette.ColorRole.HighlightedText, strong)
    palette.setColor(QPalette.ColorRole.ToolTipBase, chrome)
    palette.setColor(QPalette.ColorRole.ToolTipText, text)
    palette.setColor(QPalette.ColorRole.PlaceholderText, disabled)
    palette.setColor(QPalette.ColorRole.Light, QColor(BLUE_LINE))
    palette.setColor(QPalette.ColorRole.Mid, QColor(SPLITTER))
    palette.setColor(QPalette.ColorRole.Dark, window)
    palette.setColor(QPalette.ColorRole.Shadow, window)

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    return palette
