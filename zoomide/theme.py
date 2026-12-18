"""Dark shell theme for the ZoomIDE window.

Obsidian canvas, elevated slate cards, cool blue for the tool panes, and a
muted orange reserved for the canvas and a few hover accents. Retune a name
in :data:`PALETTE` rather than a hex buried in the stylesheet.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

# Layered surfaces. The window sits behind elevated cards.
SURFACE_CANVAS = "#0b0f17"
SURFACE_CHROME = "#0e131d"
SURFACE_PANE = "#161e2e"
SURFACE_PANE_DEEP = "#131a27"

# Text
TEXT_TITLE = "#eef3f8"
TEXT_BODY = "#9aabbf"
TEXT_MENU = "#c9d3e0"
TEXT_DISABLED = "#5e6a7c"

# Structure
BORDER = "#2a3548"
HAIRLINE = "#243044"
BLUE = "#5c9dff"
BLUE_SELECTION = "#1c3d6e"
ORANGE = "#e39a4b"
GRIP = "#3a4a62"

CARD_RADIUS = 10
GUTTER = 14
FONT_FAMILIES = ("Inter", "Cantarell", "Noto Sans", "DejaVu Sans")

# Faint canvas specks. Alpha is applied when the dots are painted.
DOT_RGBA = (138, 160, 191, 58)

PALETTE = MappingProxyType(
    {
        "surface_canvas": SURFACE_CANVAS,
        "surface_chrome": SURFACE_CHROME,
        "surface_pane": SURFACE_PANE,
        "surface_pane_deep": SURFACE_PANE_DEEP,
        "text_title": TEXT_TITLE,
        "text_body": TEXT_BODY,
        "text_menu": TEXT_MENU,
        "text_disabled": TEXT_DISABLED,
        "border": BORDER,
        "hairline": HAIRLINE,
        "blue": BLUE,
        "blue_selection": BLUE_SELECTION,
        "orange": ORANGE,
        "grip": GRIP,
    }
)


def build_stylesheet(colors: Mapping[str, str] = PALETTE) -> str:
    """Build the shell stylesheet from a palette mapping."""
    radius = CARD_RADIUS
    gutter = GUTTER
    return f"""
QMainWindow, QWidget#workspace, QSplitter {{
    background-color: {colors["surface_canvas"]};
    color: {colors["text_menu"]};
}}
QMenuBar {{
    background-color: {colors["surface_chrome"]};
    color: {colors["text_menu"]};
    border: none;
    border-bottom: 1px solid {colors["hairline"]};
    padding: 2px 8px;
    spacing: 2px;
}}
QMenuBar::item {{
    background: transparent;
    color: {colors["text_menu"]};
    padding: 5px 10px;
    border-radius: 6px;
}}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background: {colors["blue_selection"]};
    color: {colors["text_title"]};
}}
QMenu {{
    background-color: {colors["surface_pane_deep"]};
    color: {colors["text_menu"]};
    border: 1px solid {colors["border"]};
    border-radius: 8px;
    padding: 6px 0;
}}
QMenu::item {{
    background: transparent;
    color: {colors["text_menu"]};
    margin: 2px 6px;
    padding: 6px 22px 6px 12px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background-color: {colors["blue_selection"]};
    color: {colors["text_title"]};
}}
QMenu::item:disabled {{
    color: {colors["text_disabled"]};
    background: transparent;
}}
QMenu::separator {{
    height: 1px;
    background: {colors["hairline"]};
    margin: 5px 12px;
}}
QStatusBar {{
    background-color: {colors["surface_chrome"]};
    color: {colors["text_body"]};
    border: none;
    border-top: 1px solid {colors["hairline"]};
    padding: 2px 12px;
}}
QStatusBar QLabel {{
    color: {colors["text_body"]};
    background: transparent;
}}
QSplitter::handle {{
    background-color: {colors["surface_canvas"]};
}}
QSplitter::handle:horizontal {{
    width: {gutter}px;
}}
QSplitter::handle:vertical {{
    height: {gutter}px;
}}
QFrame[shellPane="placeholder"] {{
    background-color: {colors["surface_pane"]};
    border: 1px solid {colors["border"]};
    border-radius: {radius}px;
}}
QWidget#paneHeaderBlock, QWidget#paneBodyHost {{
    background: transparent;
}}
QFrame#paneAccent {{
    border: none;
    border-radius: 4px;
}}
QFrame#paneAccent[accent="blue"] {{
    background-color: {colors["blue"]};
}}
QFrame#paneAccent[accent="orange"] {{
    background-color: {colors["orange"]};
}}
QFrame#paneHairline {{
    background-color: {colors["hairline"]};
    border: none;
    min-height: 1px;
    max-height: 1px;
}}
QLabel#paneHeader {{
    background: transparent;
    color: {colors["text_title"]};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#paneBody {{
    background: transparent;
    color: {colors["text_body"]};
    font-size: 13px;
}}
QMessageBox {{
    background-color: {colors["surface_chrome"]};
}}
QMessageBox QLabel {{
    color: {colors["text_menu"]};
    background: transparent;
}}
QPushButton {{
    background-color: {colors["surface_pane"]};
    color: {colors["text_menu"]};
    border: 1px solid {colors["border"]};
    border-radius: 6px;
    padding: 5px 14px;
}}
QPushButton:hover {{
    background-color: {colors["blue_selection"]};
    color: {colors["text_title"]};
    border-color: {colors["blue"]};
}}
QPushButton:default {{
    border: 1px solid {colors["orange"]};
}}
QToolTip {{
    background-color: {colors["surface_pane_deep"]};
    color: {colors["text_menu"]};
    border: 1px solid {colors["border"]};
    padding: 4px 6px;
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
    canvas = QColor(SURFACE_CANVAS)
    chrome = QColor(SURFACE_CHROME)
    pane = QColor(SURFACE_PANE)
    title = QColor(TEXT_TITLE)
    body = QColor(TEXT_BODY)
    menu = QColor(TEXT_MENU)
    disabled = QColor(TEXT_DISABLED)
    selection = QColor(BLUE_SELECTION)

    palette.setColor(QPalette.ColorRole.Window, canvas)
    palette.setColor(QPalette.ColorRole.WindowText, menu)
    palette.setColor(QPalette.ColorRole.Base, pane)
    palette.setColor(QPalette.ColorRole.AlternateBase, chrome)
    palette.setColor(QPalette.ColorRole.Text, body)
    palette.setColor(QPalette.ColorRole.Button, chrome)
    palette.setColor(QPalette.ColorRole.ButtonText, menu)
    palette.setColor(QPalette.ColorRole.Highlight, selection)
    palette.setColor(QPalette.ColorRole.HighlightedText, title)
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(SURFACE_PANE_DEEP))
    palette.setColor(QPalette.ColorRole.ToolTipText, menu)
    palette.setColor(QPalette.ColorRole.PlaceholderText, disabled)
    palette.setColor(QPalette.ColorRole.Light, QColor(BORDER))
    palette.setColor(QPalette.ColorRole.Mid, QColor(GRIP))
    palette.setColor(QPalette.ColorRole.Dark, canvas)
    palette.setColor(QPalette.ColorRole.Shadow, canvas)

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    return palette
