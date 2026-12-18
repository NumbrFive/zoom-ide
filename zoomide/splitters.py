"""Slim gutter splitters. The gap matches the canvas; a short grip marks the handle."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QEnterEvent, QPainter, QPen
from PySide6.QtWidgets import QSplitter, QSplitterHandle, QWidget

from zoomide.theme import BLUE, GRIP, ORANGE, SURFACE_CANVAS


class GripHandle(QSplitterHandle):
    """A canvas-colored gutter with a short centered grip."""

    def __init__(self, orientation: Qt.Orientation, accent: str, parent: QSplitter) -> None:
        super().__init__(orientation, parent)
        self._accent = accent
        self._hover = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def enterEvent(self, event: QEnterEvent) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(SURFACE_CANVAS))
        color = QColor(ORANGE if self._accent == "orange" else BLUE) if self._hover else QColor(GRIP)
        pen = QPen(color)
        pen.setWidthF(2.0 if self._hover else 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        rect = self.rect()
        center = rect.center()
        if self.orientation() == Qt.Orientation.Horizontal:
            span = min(42 if self._hover else 28, max(8, rect.height() - 20))
            y1 = center.y() - span / 2
            painter.drawLine(center.x(), int(y1), center.x(), int(y1 + span))
        else:
            span = min(42 if self._hover else 28, max(8, rect.width() - 20))
            x1 = center.x() - span / 2
            painter.drawLine(int(x1), center.y(), int(x1 + span), center.y())
        painter.end()


class GripSplitter(QSplitter):
    """QSplitter whose handles are :class:`GripHandle` widgets.

    ``accent`` is ``"blue"`` or ``"orange"`` and only shows while the pointer
    is over the grip.
    """

    def __init__(
        self,
        orientation: Qt.Orientation,
        *,
        accent: str,
        parent: QWidget | None = None,
    ) -> None:
        self._accent = accent
        super().__init__(orientation, parent)

    def createHandle(self) -> QSplitterHandle:
        return GripHandle(self.orientation(), self._accent, self)
