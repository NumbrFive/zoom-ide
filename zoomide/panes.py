"""Placeholder panes for the initial shell.

Each block is a :class:`PlaceholderPane` built from a :class:`PaneSpec`.
A later phase can drop a real widget into the same splitter slot with
``MainWindow.replace_pane`` and leave the surrounding splitters in place.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True, slots=True)
class PaneSpec:
    """Identity and copy for one workspace block."""

    pane_id: str
    title: str
    description: str
    centered: bool = False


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
)

PANES: Mapping[str, PaneSpec] = MappingProxyType(
    {
        spec.pane_id: spec
        for spec in (AI_CONTEXT, PROJECT_VIEW, GIT_LOG, CANVAS)
    }
)


class _HeaderLabel(QLabel):
    """Single-line title that wraps instead of forcing the pane wider."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("paneHeader")
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def sizeHint(self) -> QSize:
        width = 220
        height = self.heightForWidth(width)
        line = self.fontMetrics().lineSpacing() + 4
        return QSize(width, max(height, line))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.fontMetrics().lineSpacing() + 4)


class _BodyLabel(QLabel):
    """Description whose size hint stays inside the pane."""

    def __init__(self, text: str, *, centered: bool, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._centered = centered
        self.setObjectName("paneBody")
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if centered:
            self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        else:
            self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    def sizeHint(self) -> QSize:
        width = 480 if self._centered else 260
        height = self.heightForWidth(width)
        if height <= 0:
            height = super().sizeHint().height()
        return QSize(width, height)

    def minimumSizeHint(self) -> QSize:
        return QSize(280 if self._centered else 80, self.fontMetrics().lineSpacing() + 4)


class PlaceholderPane(QFrame):
    """A titled block with descriptive copy and no live tool behavior.

    ``pane_id`` matches the key in :data:`PANES` and in ``MainWindow.panes``.
    """

    def __init__(self, spec: PaneSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pane_id = spec.pane_id
        self._title = spec.title
        self._description = spec.description

        self.setObjectName(f"pane_{spec.pane_id}")
        self.setProperty("shellPane", "placeholder")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName(spec.title)
        self.setAccessibleDescription(spec.description)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(160, 120)

        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)

        header = QFrame(self)
        header.setObjectName("paneHeaderBar")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 12, 8)
        header_layout.setSpacing(0)
        self._header = _HeaderLabel(spec.title, header)
        header_layout.addWidget(self._header)
        root.addWidget(header)

        body_host = QWidget(self)
        body_host.setObjectName("paneBodyHost")
        body_host.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        outer = QVBoxLayout(body_host)
        if spec.centered:
            outer.setContentsMargins(20, 16, 20, 20)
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
            outer.setContentsMargins(16, 14, 16, 16)
            self._body = _BodyLabel(spec.description, centered=False, parent=body_host)
            outer.addWidget(self._body, 0, Qt.AlignmentFlag.AlignTop)
            outer.addStretch(1)
        root.addWidget(body_host, 1)

    @property
    def title(self) -> str:
        return self._title

    @property
    def description(self) -> str:
        return self._description
