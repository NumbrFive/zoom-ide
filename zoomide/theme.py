"""Styles for the initial window shell."""

SHELL_STYLESHEET = """
QMainWindow, QWidget#workspace {
    background-color: #e6ebf1;
}
QMenuBar {
    background-color: #f6f8fb;
    border-bottom: 1px solid #d0d7e0;
    padding: 2px 4px;
    spacing: 2px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 10px;
    border-radius: 3px;
}
QMenuBar::item:selected {
    background: #dceae3;
}
QStatusBar {
    background-color: #e6ebf1;
    color: #3e4a59;
    border-top: 1px solid #d0d7e0;
}
QSplitter::handle {
    background-color: #4d5d6e;
}
QSplitter::handle:hover {
    background-color: #1f7a45;
}
QSplitter::handle:pressed {
    background-color: #185c34;
}
QSplitter::handle:horizontal {
    width: 8px;
}
QSplitter::handle:vertical {
    height: 8px;
}
QFrame[shellPane="placeholder"] {
    background-color: #ffffff;
    border: 1px solid #b7c3d0;
}
QFrame#paneHeaderBar {
    background-color: #e7f3ec;
    border: none;
    border-bottom: 1px solid #c5ddd0;
}
QLabel#paneHeader {
    background: transparent;
    color: #10281c;
    font-size: 13px;
    font-weight: bold;
}
QLabel#paneBody {
    background: transparent;
    color: #243040;
    font-size: 13px;
}
"""
