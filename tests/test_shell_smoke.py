"""Smoke test for the ZoomIDE window shell.

Run from the repository root::

    QT_QPA_PLATFORM=offscreen python -m unittest tests.test_shell_smoke
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QFrame, QLabel, QMenu, QPushButton, QSplitter

from zoomide import __version__
from zoomide.app import create_application, main, run
from zoomide.branding import load_svg_renderer
from zoomide.main_window import MainWindow
from zoomide.panes import PANES, AIChatPane, PlaceholderPane

REQUIRED_PHRASES = {
    "project_view": ("Project file hierarchy",),
    "git_log": ("Git commit history",),
    "canvas": ("Unlimited-altitude zoomable code canvas",),
}


def menu_map(window: MainWindow) -> dict[str, QMenu]:
    found: dict[str, QMenu] = {}
    for action in window.menuBar().actions():
        menu = action.menu()
        if menu is None:
            continue
        found[menu.title().replace("&", "")] = menu
    return found


def action_labels(menu: QMenu) -> list[str]:
    return [
        action.text().replace("&", "")
        for action in menu.actions()
        if not action.isSeparator()
    ]


class ShellSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = create_application(["zoomide"])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.window = MainWindow()
        cls.window.show()
        cls.app.processEvents()
        cls.window.apply_default_layout()
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.close()
        cls.app.processEvents()

    def test_offscreen_platform_and_window_title(self) -> None:
        self.assertEqual(self.app.platformName(), "offscreen")
        self.assertEqual(self.window.windowTitle(), "ZoomIDE")
        self.assertEqual(self.window.objectName(), "zoomideMainWindow")
        self.assertFalse(self.window.windowIcon().isNull())
        self.assertFalse(self.app.windowIcon().isNull())
        self.assertTrue(self.window.isVisible())
        self.assertTrue(self.window.menuBar().isVisible())

    def test_four_menus(self) -> None:
        menus = menu_map(self.window)
        self.assertEqual(list(menus), ["File", "Edit", "Tools", "Help"])
        self.assertEqual(menus["File"].objectName(), "menuFile")
        self.assertEqual(menus["Edit"].objectName(), "menuEdit")
        self.assertEqual(menus["Tools"].objectName(), "menuTools")
        self.assertEqual(menus["Help"].objectName(), "menuHelp")
        for menu in menus.values():
            self.assertTrue(menu.isEnabled())

        self.assertEqual(action_labels(menus["File"]), ["Exit"])
        exit_action = menus["File"].actions()[0]
        self.assertTrue(exit_action.isEnabled())
        self.assertEqual(exit_action.shortcut(), QKeySequence(QKeySequence.StandardKey.Quit))

        edit_labels = action_labels(menus["Edit"])
        self.assertEqual(edit_labels, ["Undo", "Redo", "Cut", "Copy", "Paste"])
        edit_actions = [action for action in menus["Edit"].actions() if not action.isSeparator()]
        self.assertTrue(all(not action.isEnabled() for action in edit_actions))

        self.assertEqual(
            action_labels(menus["Tools"]),
            ["AI Provider Settings...", "Reset Pane Layout"],
        )
        settings_action = next(
            action
            for action in menus["Tools"].actions()
            if action.objectName() == "actionAIProviderSettings"
        )
        reset_action = next(
            action
            for action in menus["Tools"].actions()
            if action.objectName() == "actionResetPaneLayout"
        )
        self.assertTrue(settings_action.isEnabled())
        self.assertTrue(reset_action.isEnabled())

        self.assertEqual(action_labels(menus["Help"]), ["About ZoomIDE", "About Qt"])
        self.assertTrue(all(action.isEnabled() for action in menus["Help"].actions()))

    def test_exit_closes_its_window(self) -> None:
        extra = MainWindow()
        extra.show()
        self.app.processEvents()
        exit_action = menu_map(extra)["File"].actions()[0]
        exit_action.trigger()
        self.app.processEvents()
        self.assertFalse(extra.isVisible())

    def test_reset_layout_restores_proportions(self) -> None:
        self.window.outer_splitter.setSizes([220, 900])
        self.app.processEvents()
        self.assertLess(self.window.outer_splitter.sizes()[0], 350)
        reset_action = next(
            action
            for action in menu_map(self.window)["Tools"].actions()
            if action.objectName() == "actionResetPaneLayout"
        )
        reset_action.trigger()
        self.app.processEvents()
        self.assertEqual(self.window.statusBar().currentMessage(), "Pane layout restored")
        sizes = self.window.outer_splitter.sizes()
        ratio = sizes[0] / sum(sizes)
        self.assertGreater(ratio, 0.34, msg=str(sizes))
        self.assertLess(ratio, 0.54, msg=str(sizes))

    def test_splitter_topology_and_handles(self) -> None:
        outer = self.window.outer_splitter
        left = self.window.left_splitter
        bottom = self.window.bottom_splitter
        panes = self.window.panes

        self.assertEqual(len(self.window.findChildren(QSplitter)), 3)
        self.assertEqual(outer.objectName(), "splitterOuter")
        self.assertEqual(left.objectName(), "splitterLeft")
        self.assertEqual(bottom.objectName(), "splitterBottom")
        self.assertEqual(outer.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(left.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(bottom.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(outer.count(), 2)
        self.assertEqual(left.count(), 2)
        self.assertEqual(bottom.count(), 2)
        self.assertEqual(outer.indexOf(left), 0)
        self.assertEqual(outer.indexOf(panes["canvas"]), 1)
        self.assertEqual(left.indexOf(panes["ai_context"]), 0)
        self.assertEqual(left.indexOf(bottom), 1)
        self.assertEqual(bottom.indexOf(panes["project_view"]), 0)
        self.assertEqual(bottom.indexOf(panes["git_log"]), 1)

        for splitter in (outer, left, bottom):
            self.assertFalse(splitter.childrenCollapsible())
            self.assertGreaterEqual(splitter.handleWidth(), 6)
            self.assertLessEqual(splitter.handleWidth(), 18)
            handle = splitter.handle(1)
            self.assertIsNotNone(handle)
            self.assertTrue(handle.isEnabled())

    def test_placeholder_panes_show_their_descriptions(self) -> None:
        self.assertEqual(list(PANES), ["ai_context", "project_view", "git_log", "canvas"])
        self.assertEqual(len(self.window.findChildren(PlaceholderPane)), 3)
        ai = self.window.panes["ai_context"]
        self.assertIsInstance(ai, AIChatPane)
        self.assertEqual(ai.objectName(), "pane_ai_context")
        self.assertEqual(ai.accessibleName(), PANES["ai_context"].title)
        self.assertTrue(ai.isVisible())
        self.assertGreater(ai.width(), 80)
        self.assertGreater(ai.height(), 80)
        header = ai.findChild(QLabel, "paneHeader")
        self.assertIsNotNone(header)
        assert header is not None
        self.assertEqual(header.text(), "AI Context / Chat")
        self.assertIsNotNone(ai.findChild(QFrame, "paneAccent"))
        self.assertIsNotNone(ai.findChild(QLabel, "aiProviderPill"))
        self.assertIsNotNone(ai.findChild(QPushButton, "aiNewChatButton"))
        self.assertIsNotNone(ai.findChild(QPushButton, "aiSettingsButton"))
        self.assertIsNotNone(ai.findChild(QPushButton, "aiSendButton"))
        empty = ai.findChild(QLabel, "aiEmptyState")
        self.assertIsNotNone(empty)
        assert empty is not None
        self.assertTrue(empty.isVisible())
        self.assertTrue(empty.text().strip())
        for pane_id, spec in PANES.items():
            if pane_id == "ai_context":
                continue
            pane = self.window.panes[pane_id]
            self.assertIsInstance(pane, PlaceholderPane)
            self.assertEqual(pane.objectName(), f"pane_{pane_id}")
            self.assertEqual(pane.title, spec.title)
            self.assertEqual(pane.description, spec.description)
            self.assertEqual(pane.accessibleName(), spec.title)
            self.assertTrue(pane.isVisible())
            self.assertGreater(pane.width(), 80, msg=pane.objectName())
            self.assertGreater(pane.height(), 80, msg=pane.objectName())
            header = pane.findChild(QLabel, "paneHeader")
            body = pane.findChild(QLabel, "paneBody")
            self.assertIsNotNone(header)
            self.assertIsNotNone(body)
            assert header is not None and body is not None
            self.assertEqual(header.text(), spec.title)
            self.assertEqual(body.text(), spec.description)
            self.assertTrue(header.isVisible())
            self.assertTrue(body.isVisible())
            self.assertTrue(body.wordWrap())
            self.assertEqual(pane.accent, "orange" if pane_id == "canvas" else "blue")
            self.assertEqual(pane.shows_dot_grid, pane_id == "canvas")
            self.assertIsNotNone(pane.findChild(QFrame, "paneAccent"))
            self.assertIsNotNone(pane.findChild(QFrame, "paneHairline"))
            folded = pane.description.casefold()
            for phrase in REQUIRED_PHRASES[pane_id]:
                self.assertIn(phrase.casefold(), folded, msg=pane_id)

    def test_default_geometry_matches_the_sketch(self) -> None:
        self.window.apply_default_layout()
        self.app.processEvents()
        panes = self.window.panes

        def center(widget: QWidget) -> tuple[int, int]:
            point = widget.mapTo(self.window, widget.rect().center())
            return point.x(), point.y()

        ai_x, ai_y = center(panes["ai_context"])
        project_x, project_y = center(panes["project_view"])
        git_x, git_y = center(panes["git_log"])
        canvas_x, _canvas_y = center(panes["canvas"])

        self.assertLess(ai_y, project_y)
        self.assertLess(project_x, git_x)
        self.assertAlmostEqual(project_y, git_y, delta=20)
        self.assertLess(ai_x, canvas_x)
        self.assertLess(git_x, canvas_x)
        self.assertGreater(panes["canvas"].height(), panes["ai_context"].height())
        self.assertGreater(panes["canvas"].height(), panes["git_log"].height())

        outer = self.window.outer_splitter.sizes()
        left = self.window.left_splitter.sizes()
        bottom = self.window.bottom_splitter.sizes()
        self.assertGreater(outer[1], outer[0], msg=str(outer))
        self.assertGreater(outer[0] / sum(outer), 0.34, msg=str(outer))
        self.assertLess(outer[0] / sum(outer), 0.54, msg=str(outer))
        self.assertGreater(left[0] / sum(left), 0.40, msg=str(left))
        self.assertLess(left[0] / sum(left), 0.60, msg=str(left))
        self.assertGreater(bottom[0] / sum(bottom), 0.45, msg=str(bottom))
        self.assertLess(bottom[0] / sum(bottom), 0.70, msg=str(bottom))

    def test_replace_pane_keeps_the_slot(self) -> None:
        previous = self.window.panes["git_log"]
        replacement = QLabel("swapped git pane")
        replacement.setObjectName("swappedGit")
        try:
            returned = self.window.replace_pane("git_log", replacement)
            self.app.processEvents()
            self.assertIs(returned, previous)
            self.assertIs(self.window.panes["git_log"], replacement)
            self.assertEqual(self.window.bottom_splitter.indexOf(replacement), 1)
            self.assertEqual(self.window.bottom_splitter.indexOf(previous), -1)
            self.assertEqual(self.window.bottom_splitter.indexOf(self.window.panes["project_view"]), 0)
            self.assertIn("commit history", previous.description.casefold())
            with self.assertRaises(KeyError):
                self.window.replace_pane("missing", QLabel("nope"))
        finally:
            self.window.replace_pane("git_log", previous)
            self.app.processEvents()
            self.assertIs(self.window.panes["git_log"], previous)
            self.assertEqual(self.window.bottom_splitter.indexOf(previous), 1)

    def test_svg_assets_and_about_dialog(self) -> None:
        for name in ("icon.svg", "logo.svg"):
            renderer = load_svg_renderer(name)
            self.assertTrue(renderer.isValid(), msg=name)
            self.assertGreater(renderer.viewBoxF().width(), 0, msg=name)
            self.assertGreater(renderer.viewBoxF().height(), 0, msg=name)

        dialog = self.window.create_about_dialog()
        self.assertEqual(dialog.windowTitle(), "About ZoomIDE")
        logo = dialog.findChild(QLabel, "aboutLogo")
        name = dialog.findChild(QLabel, "aboutName")
        version = dialog.findChild(QLabel, "aboutVersion")
        description = dialog.findChild(QLabel, "aboutDescription")
        self.assertIsNotNone(logo)
        self.assertIsNotNone(name)
        self.assertIsNotNone(version)
        self.assertIsNotNone(description)
        assert logo is not None and name is not None
        assert version is not None and description is not None
        pixmap = logo.pixmap()
        self.assertIsNotNone(pixmap)
        assert pixmap is not None
        self.assertFalse(pixmap.isNull())
        self.assertGreater(pixmap.width(), 200)
        self.assertEqual(name.text(), "ZoomIDE")
        self.assertIn(__version__, version.text())
        self.assertIn("zoomable", description.text().casefold())
        dialog.close()

    def test_package_metadata_and_module_entry(self) -> None:
        with (ROOT / "pyproject.toml").open("rb") as handle:
            packaged = tomllib.load(handle)
        project = packaged["project"]
        self.assertEqual(project["version"], __version__)
        self.assertEqual(project["requires-python"], ">=3.11")
        self.assertTrue(any(dep.startswith("PySide6") for dep in project["dependencies"]))
        self.assertEqual(project["scripts"]["zoomide"], "zoomide.app:run")
        self.assertIn("assets/*.svg", packaged["tool"]["setuptools"]["package-data"]["zoomide"])
        self.assertEqual(run.__module__, "zoomide.app")
        self.assertEqual(main.__module__, "zoomide.app")
        self.assertTrue(callable(main))

        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["PYTHONPATH"] = os.pathsep.join(
            [str(ROOT), env.get("PYTHONPATH", "")]
        )
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import zoomide.__main__ as entry; "
                    "from zoomide.app import main, run; "
                    "assert entry.main is main; "
                    "assert entry.run is run"
                ),
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)


if __name__ == "__main__":
    unittest.main()
