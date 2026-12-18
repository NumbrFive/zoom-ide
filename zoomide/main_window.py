"""Top-level ZoomIDE window and the split-pane workspace."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from zoomide.about import AboutDialog
from zoomide.branding import app_icon
from zoomide.panes import (
    AI_CONTEXT,
    CANVAS,
    GIT_LOG,
    PROJECT_VIEW,
    AIChatPane,
    PaneSpec,
    PlaceholderPane,
)
from zoomide.splitters import GripSplitter
from zoomide.theme import GUTTER, SHELL_STYLESHEET

DEFAULT_WINDOW_SIZE = (1280, 800)
MINIMUM_WINDOW_SIZE = (960, 640)
HANDLE_WIDTH = GUTTER

# Left column / canvas, then the left column's top / bottom, then project / git.
OUTER_RATIO = (44, 56)
LEFT_RATIO = (1, 1)
BOTTOM_RATIO = (56, 44)

_LATER = "Not available in this shell yet."


class MainWindow(QMainWindow):
    """ZoomIDE shell.

    The workspace is three splitters:

    * ``outer_splitter`` (horizontal): left column and full-height canvas
    * ``left_splitter`` (vertical): AI chat above the bottom row
    * ``bottom_splitter`` (horizontal): project view and git log

    The top-left slot is the live AI chat pane. The other three slots are
    placeholders. ``replace_pane`` swaps the widget in a slot and leaves that
    nesting in place.
    """

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("zoomideMainWindow")
        self.setWindowTitle("ZoomIDE")
        self.setAccessibleName("ZoomIDE")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(SHELL_STYLESHEET)
        self.resize(*DEFAULT_WINDOW_SIZE)
        self.setMinimumSize(*MINIMUM_WINDOW_SIZE)

        self.panes: dict[str, QWidget] = {}
        self._applied_initial_layout = False

        self.statusBar()
        self._build_menus()
        self._build_workspace()
        self.apply_default_layout()
        self.statusBar().showMessage("Ready")

    def _build_menus(self) -> None:
        bar = self.menuBar()
        bar.setNativeMenuBar(False)

        self.menu_file = bar.addMenu("&File")
        self.menu_file.setObjectName("menuFile")
        self.exit_action = QAction("E&xit", self)
        self.exit_action.setObjectName("actionExit")
        self.exit_action.setShortcut(QKeySequence(QKeySequence.StandardKey.Quit))
        self.exit_action.setMenuRole(QAction.MenuRole.QuitRole)
        self.exit_action.setStatusTip("Quit ZoomIDE")
        self.exit_action.triggered.connect(self.close)
        self.menu_file.addAction(self.exit_action)

        self.menu_edit = bar.addMenu("&Edit")
        self.menu_edit.setObjectName("menuEdit")
        edit_actions = (
            ("&Undo", QKeySequence.StandardKey.Undo),
            ("&Redo", QKeySequence.StandardKey.Redo),
            ("Cu&t", QKeySequence.StandardKey.Cut),
            ("&Copy", QKeySequence.StandardKey.Copy),
            ("&Paste", QKeySequence.StandardKey.Paste),
        )
        for index, (text, shortcut) in enumerate(edit_actions):
            if index == 2:
                self.menu_edit.addSeparator()
            action = QAction(text, self)
            action.setShortcut(QKeySequence(shortcut))
            action.setEnabled(False)
            action.setStatusTip(_LATER)
            self.menu_edit.addAction(action)

        self.menu_tools = bar.addMenu("&Tools")
        self.menu_tools.setObjectName("menuTools")
        self.ai_settings_action = QAction("AI Provider &Settings...", self)
        self.ai_settings_action.setObjectName("actionAIProviderSettings")
        self.ai_settings_action.setStatusTip("Choose the AI provider, model, and API key")
        self.ai_settings_action.triggered.connect(self._show_ai_settings)
        self.menu_tools.addAction(self.ai_settings_action)
        self.menu_tools.addSeparator()
        self.reset_layout_action = QAction("&Reset Pane Layout", self)
        self.reset_layout_action.setObjectName("actionResetPaneLayout")
        self.reset_layout_action.setStatusTip("Restore the initial pane proportions")
        self.reset_layout_action.triggered.connect(self._reset_layout)
        self.menu_tools.addAction(self.reset_layout_action)

        self.menu_help = bar.addMenu("&Help")
        self.menu_help.setObjectName("menuHelp")
        self.about_action = QAction("&About ZoomIDE", self)
        self.about_action.setObjectName("actionAboutZoomIDE")
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.setStatusTip("About ZoomIDE")
        self.about_action.triggered.connect(self._show_about)
        self.menu_help.addAction(self.about_action)
        about_qt = QAction("About &Qt", self)
        about_qt.setObjectName("actionAboutQt")
        about_qt.setMenuRole(QAction.MenuRole.AboutQtRole)
        about_qt.setStatusTip("About Qt, the UI toolkit ZoomIDE is built with")
        about_qt.triggered.connect(self._show_about_qt)
        self.menu_help.addAction(about_qt)

    def _build_workspace(self) -> None:
        ai = self._add_pane(AI_CONTEXT)
        project = self._add_pane(PROJECT_VIEW)
        git_log = self._add_pane(GIT_LOG)
        canvas = self._add_pane(CANVAS)

        self.bottom_splitter = self._make_splitter(
            "splitterBottom",
            Qt.Orientation.Horizontal,
            [project, git_log],
            BOTTOM_RATIO,
            accent="blue",
        )
        self.left_splitter = self._make_splitter(
            "splitterLeft",
            Qt.Orientation.Vertical,
            [ai, self.bottom_splitter],
            LEFT_RATIO,
            accent="blue",
        )
        self.outer_splitter = self._make_splitter(
            "splitterOuter",
            Qt.Orientation.Horizontal,
            [self.left_splitter, canvas],
            OUTER_RATIO,
            accent="orange",
        )

        workspace = QWidget(self)
        workspace.setObjectName("workspace")
        workspace.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(workspace)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(0)
        layout.addWidget(self.outer_splitter)
        self.setCentralWidget(workspace)

    def _add_pane(self, spec: PaneSpec) -> QWidget:
        if spec.pane_id == AI_CONTEXT.pane_id:
            pane: QWidget = AIChatPane()
        else:
            pane = PlaceholderPane(spec)
        self.panes[spec.pane_id] = pane
        return pane

    def _make_splitter(
        self,
        name: str,
        orientation: Qt.Orientation,
        widgets: list[QWidget],
        ratio: tuple[int, ...],
        *,
        accent: str,
    ) -> GripSplitter:
        splitter = GripSplitter(orientation, accent=accent)
        splitter.setObjectName(name)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(HANDLE_WIDTH)
        splitter.setOpaqueResize(True)
        for index, widget in enumerate(widgets):
            splitter.addWidget(widget)
            splitter.setStretchFactor(index, ratio[index])
        return splitter

    def replace_pane(self, pane_id: str, widget: QWidget) -> QWidget:
        """Replace the widget in one pane slot.

        The splitters stay as they are. The returned widget is the previous
        contents of the slot, still alive and no longer inside the splitter.
        """
        if pane_id not in self.panes:
            raise KeyError(pane_id)
        previous = self.panes[pane_id]
        if isinstance(previous, AIChatPane) and previous is not widget:
            previous.shutdown()
        parent = previous.parentWidget()
        if not isinstance(parent, QSplitter):
            raise RuntimeError(f"Pane {pane_id!r} is not inside a splitter.")
        index = parent.indexOf(previous)
        parent.replaceWidget(index, widget)
        widget.show()
        self.panes[pane_id] = widget
        return previous

    def apply_default_layout(self) -> None:
        """Restore the initial pane proportions inside the current window size."""
        self._apply_ratio(
            self.outer_splitter,
            OUTER_RATIO,
            self._span(self.outer_splitter, horizontal=True),
        )
        self._apply_ratio(
            self.left_splitter,
            LEFT_RATIO,
            self._span(self.left_splitter, horizontal=False),
        )
        bottom_span = sum(self.bottom_splitter.sizes())
        if bottom_span <= 1:
            outer_sizes = self.outer_splitter.sizes()
            bottom_span = outer_sizes[0] if outer_sizes else 1
        self._apply_ratio(self.bottom_splitter, BOTTOM_RATIO, bottom_span)

    def _reset_layout(self) -> None:
        self.apply_default_layout()
        self.statusBar().showMessage("Pane layout restored", 3000)

    def _span(self, splitter: QSplitter, *, horizontal: bool) -> int:
        current = sum(splitter.sizes())
        if current > 1:
            return current
        live = splitter.width() if horizontal else splitter.height()
        if live > 1:
            return live
        if horizontal:
            return max(self.width() - 16, 1)
        return max(self.height() - 64, 1)

    @staticmethod
    def _apply_ratio(splitter: QSplitter, ratio: tuple[int, ...], total: int) -> None:
        if total <= 1:
            return
        weight = sum(ratio)
        sizes = [max(1, total * part // weight) for part in ratio]
        sizes[-1] = max(1, total - sum(sizes[:-1]))
        splitter.setSizes(sizes)

    def create_about_dialog(self) -> QDialog:
        """Build the About box without entering a modal loop."""
        return AboutDialog(self)

    def _show_ai_settings(self) -> None:
        pane = self.panes.get(AI_CONTEXT.pane_id)
        if isinstance(pane, AIChatPane):
            pane.open_settings()
            return
        self.statusBar().showMessage("AI chat pane is not open", 3000)

    def _shutdown_chat(self) -> None:
        pane = self.panes.get(AI_CONTEXT.pane_id)
        if isinstance(pane, AIChatPane):
            pane.shutdown()

    def _show_about(self) -> None:
        self.create_about_dialog().exec()

    def _show_about_qt(self) -> None:
        QMessageBox.aboutQt(self, "About Qt")

    def closeEvent(self, event: QCloseEvent) -> None:
        self._shutdown_chat()
        super().closeEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._applied_initial_layout:
            self._applied_initial_layout = True
            QTimer.singleShot(0, self.apply_default_layout)
