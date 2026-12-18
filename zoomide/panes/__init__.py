"""Workspace panes.

Project, git, and canvas are still placeholders. The AI chat pane lives in
:mod:`zoomide.panes.ai_chat` and occupies the top-left slot.
``MainWindow.replace_pane`` can swap any slot without rebuilding the splitters.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from zoomide.panes.ai_chat import AIChatPane
from zoomide.theme import CARD_RADIUS, DOT_RGBA


@dataclass(frozen=True, slots=True)
class PaneSpec:
    """Identity and copy for one workspace block."""

    pane_id: str
    title: str
    description: str
    centered: bool = False
    accent: str = "blue"
    dot_grid: bool = False


AI_CONTEXT = PaneSpec(
    pane_id="ai_context",
    title="AI Context / Chat",
    description=(
        "AI chat and context for the open project. Bring your own API key "
        "for Grok or another provider. This pane will hold the conversation "
        "for the project."
    ),
)

PROJECT_VIEW = PaneSpec(
    pane_id="project_view",
    title="Project View / File Hierarchy",
    description=(
        "Project file hierarchy. Folders and files in the open project "
        "will be listed in this pane."
    ),
)

GIT_LOG = PaneSpec(
    pane_id="git_log",
    title="Git Log",
    description=(
        "Git commit history for the open repository. Commits will be "
        "listed in this pane."
    ),
)

CANVAS = PaneSpec(
    pane_id="canvas",
    title="Zoomable Canvas",
    description=(
        "Unlimited-altitude zoomable code canvas. Series flows left to "
        "right, and parallel work stacks vertically. Zoomed out, a block "
        "shows its title and description. Zoomed in, its Python sits beside "
        "the blocks it calls."
    ),
    centered=True,
    accent="orange",
    dot_grid=True,
)

PANES: Mapping[str, PaneSpec] = MappingProxyType(
    {
        spec.pane_id: spec
        for spec in (AI_CONTEXT, PROJECT_VIEW, GIT_LOG, CANVAS)
    }
)


class _HeaderLabel(QLabel):
    """Title that wraps instead of forcing the pane wider."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("paneHeader")
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        font = QFont(self.font())
        font.setWeight(QFont.Weight.DemiBold)
        self.setFont(font)

    def sizeHint(self) -> QSize:
        width = 220
        height = self.heightForWidth(width)
        line = self.fontMetrics().lineSpacing() + 2
        return QSize(width, max(height, line))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.fontMetrics().lineSpacing() + 2)


class _BodyLabel(QLabel):
    """Description whose size hint stays inside the pane."""

    def __init__(self, text: str, *, centered: bool, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._centered = centered
        self.setObjectName("paneBody")
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if centered:
            self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        else:
            self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    def sizeHint(self) -> QSize:
        width = 440 if self._centered else 260
        height = self.heightForWidth(width)
        if height <= 0:
            height = super().sizeHint().height()
        return QSize(width, height)

    def minimumSizeHint(self) -> QSize:
        return QSize(260 if self._centered else 80, self.fontMetrics().lineSpacing() + 4)


class PlaceholderPane(QFrame):
    """A rounded card with a title, accent, and descriptive copy.

    ``pane_id`` matches the key in :data:`PANES` and in ``MainWindow.panes``.
    The canvas card paints a faint dot grid behind its copy.
    """

    def __init__(self, spec: PaneSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pane_id = spec.pane_id
        self._title = spec.title
        self._description = spec.description
        self._accent = spec.accent
        self._dot_grid = spec.dot_grid

        self.setObjectName(f"pane_{spec.pane_id}")
        self.setProperty("shellPane", "placeholder")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName(spec.title)
        self.setAccessibleDescription(spec.description)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(160, 120)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget(self)
        header.setObjectName("paneHeaderBlock")
        header.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(18, 16, 18, 0)
        header_layout.setSpacing(12)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        accent = QFrame(header)
        accent.setObjectName("paneAccent")
        accent.setProperty("accent", spec.accent)
        accent.setFixedSize(8, 8)
        accent.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._header = _HeaderLabel(spec.title, header)
        row.addWidget(accent, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self._header, 1)
        header_layout.addLayout(row)

        hairline = QFrame(header)
        hairline.setObjectName("paneHairline")
        hairline.setFixedHeight(1)
        hairline.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header_layout.addWidget(hairline)
        root.addWidget(header)

        body_host = QWidget(self)
        body_host.setObjectName("paneBodyHost")
        body_host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer = QVBoxLayout(body_host)
        if spec.centered:
            outer.setContentsMargins(28, 18, 28, 24)
            outer.addStretch(1)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addStretch(1)
            self._body = _BodyLabel(spec.description, centered=True, parent=body_host)
            row.addWidget(self._body, 0, Qt.AlignmentFlag.AlignHCenter)
            row.addStretch(1)
            outer.addLayout(row)
            outer.addStretch(1)
        else:
            outer.setContentsMargins(18, 14, 18, 18)
            self._body = _BodyLabel(spec.description, centered=False, parent=body_host)
            outer.addWidget(self._body, 0, Qt.AlignmentFlag.AlignTop)
            outer.addStretch(1)
        root.addWidget(body_host, 1)
        self._polish(accent)

    @staticmethod
    def _polish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)

    @property
    def title(self) -> str:
        return self._title

    @property
    def description(self) -> str:
        return self._description

    @property
    def accent(self) -> str:
        return self._accent

    @property
    def shows_dot_grid(self) -> bool:
        return self._dot_grid

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        if not self._dot_grid:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(rect, CARD_RADIUS, CARD_RADIUS)
        painter.setClipPath(clip)

        hairline = self.findChild(QWidget, "paneHairline")
        if hairline is not None:
            top = float(hairline.mapTo(self, hairline.rect().bottomLeft()).y()) + 10
        else:
            top = rect.top() + 48
        top = max(top, rect.top())

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*DOT_RGBA))
        spacing = 22
        radius = 1.15
        y = top - (top % spacing)
        if y < top:
            y += spacing
        while y < rect.bottom() - 8:
            x = rect.left() - (rect.left() % spacing)
            if x < rect.left():
                x += spacing
            while x < rect.right() - 6:
                painter.drawEllipse(QPointF(x, y), radius, radius)
                x += spacing
            y += spacing
        painter.end()


__all__ = [
    "AIChatPane",
    "AI_CONTEXT",
    "CANVAS",
    "GIT_LOG",
    "PANES",
    "PROJECT_VIEW",
    "PaneSpec",
    "PlaceholderPane",
]
