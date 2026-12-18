"""ZoomIDE mark and wordmark, loaded from the packaged SVG assets."""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def read_asset(name: str) -> bytes:
    """Return the bytes of a file in ``zoomide/assets``."""
    resource = files("zoomide").joinpath("assets", name)
    data = resource.read_bytes()
    if not data:
        raise RuntimeError(f"SVG asset {name} is empty.")
    return data


def load_svg_renderer(name: str) -> QSvgRenderer:
    """Load one packaged SVG. Raises if Qt cannot parse it."""
    renderer = QSvgRenderer(QByteArray(read_asset(name)))
    if not renderer.isValid() or renderer.viewBoxF().isEmpty():
        raise RuntimeError(f"Qt could not load SVG asset {name}.")
    return renderer


def render_svg(
    name: str,
    width: int,
    *,
    background: str | None = None,
) -> QPixmap:
    """Rasterize a packaged SVG at ``width`` pixels, keeping its aspect ratio."""
    if width < 1:
        raise ValueError("width must be positive")
    renderer = load_svg_renderer(name)
    view_box = renderer.viewBoxF()
    height = max(1, round(width * view_box.height() / view_box.width()))
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(background) if background else Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, width, height))
    painter.end()
    return QPixmap.fromImage(image)


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """Multi-resolution window icon rendered from ``icon.svg``."""
    renderer = load_svg_renderer("icon.svg")
    icon = QIcon()
    for size in _ICON_SIZES:
        image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        renderer.render(painter, QRectF(0, 0, size, size))
        painter.end()
        icon.addPixmap(QPixmap.fromImage(image))
    if icon.isNull():
        raise RuntimeError("Rendered window icon is empty.")
    return icon
