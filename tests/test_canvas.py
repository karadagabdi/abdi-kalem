"""Çizim katmanı regresyon testleri (Qt ekransız modda)."""
import time
import unittest
from pathlib import Path
from unittest import mock

from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import QApplication

from abdi_kalem import canvas as canvas_module
from abdi_kalem.canvas import Canvas
from abdi_kalem.model import Document, Stroke
from abdi_kalem.settings import PALETTE, Settings

app = QApplication.instance() or QApplication([])


def process(seconds=0.0):
    end = time.monotonic() + seconds
    while True:
        app.processEvents()
        if time.monotonic() >= end:
            return
        time.sleep(0.01)


def mouse(c, kind, x, y, button=Qt.MouseButton.LeftButton):
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    ev = QMouseEvent(kind, QPointF(x, y), QPointF(x, y), button, buttons, Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseButtonPress: c.mousePressEvent, QEvent.Type.MouseMove: c.mouseMoveEvent,
     QEvent.Type.MouseButtonRelease: c.mouseReleaseEvent}[kind](ev)


def key(c, k, mods=Qt.KeyboardModifier.NoModifier, text=""):
    c.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, mods, text))


class CanvasTestCase(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.c = Canvas(Settings.load(), self.doc, log=lambda *_: None)
        self.c.start("draw", collapsed=False)
        self.c.resize(1200, 800)
        process()
        self.addCleanup(self.c.deleteLater)


class ScreenshotTest(CanvasTestCase):
    def test_double_screenshot_keeps_toolbar(self):
        with mock.patch.object(canvas_module.shutil, "which", return_value=None), \
                mock.patch.object(Canvas, "_pictures_dir", return_value=Path(canvas_module.SESSION_FILE).parent):
            self.c.screenshot()
            self.c.screenshot()  # ikinci çağrı ilkini bozmamalı
            process(0.3)
        self.assertFalse(self.c._capturing)
        self.assertTrue(self.c.toolbar.isVisible())
        self.assertFalse(self.c.capture_hidden)


class EraseTest(CanvasTestCase):
    def test_erase_then_page_switch_is_undoable(self):
        line = Stroke("pen", ((100, 100), (300, 100)), "#E53935", 4.0)
        self.doc.page.add(line)
        first_page = self.doc.page
        mouse(self.c, QEvent.Type.MouseButtonPress, 200, 100, Qt.MouseButton.RightButton)
        self.assertNotEqual(first_page.items, [line])  # silindi
        self.c.new_page()  # silgi sürerken sayfa değişti
        mouse(self.c, QEvent.Type.MouseButtonRelease, 200, 100, Qt.MouseButton.RightButton)
        self.c.go_page(-1)
        self.assertIs(self.doc.page, first_page)
        self.c.undo()
        self.assertEqual(first_page.items, [line])

    def test_partial_eraser_splits_line(self):
        self.doc.page.add(Stroke("pen", ((100, 100), (300, 100)), "#E53935", 2.0))
        self.c.select_tool("eraser", from_toolbar=False)
        mouse(self.c, QEvent.Type.MouseButtonPress, 200, 100)
        mouse(self.c, QEvent.Type.MouseButtonRelease, 200, 100)
        self.assertEqual(len(self.doc.page.items), 2)


class ModeTest(CanvasTestCase):
    def test_curtain_not_painted_in_pass_mode(self):
        self.c.toggle_curtain()
        center = (600, 400)
        dark = self.c.grab().toImage().pixelColor(*center)
        self.assertLess(dark.lightness(), 60)
        self.c.set_mode("pass")
        light = self.c.grab().toImage().pixelColor(*center)
        self.assertEqual(dark.alpha(), 255)   # çizim modunda perde ekranı kapatır
        self.assertEqual(light.alpha(), 0)    # fare modunda tamamen saydam

    def test_opaque_board_returns_after_pass_mode(self):
        self.c.set_board("kareli")
        self.c.set_mode("pass")
        self.assertEqual(self.doc.board, "seffaf")
        self.c.set_mode("draw")
        self.assertEqual(self.doc.board, "kareli")

    def test_toolbar_follows_mode(self):
        self.c.set_mode("pass")
        self.assertFalse(self.c.toolbar.mode.draw_mode)
        self.c.handle_command("toggle")
        self.assertEqual(self.c.mode, "draw")
        self.assertTrue(self.c.toolbar.mode.draw_mode)


class KeyboardTest(CanvasTestCase):
    """Klavye kısayollarının öncelik sırası (yeniden yapılandırmada korunmalı)."""

    def test_tool_keys(self):
        for k, tool in ((Qt.Key.Key_P, "pen"), (Qt.Key.Key_H, "highlighter"), (Qt.Key.Key_S, "smart"),
                        (Qt.Key.Key_F, "fade"), (Qt.Key.Key_L, "laser"), (Qt.Key.Key_R, "rect"),
                        (Qt.Key.Key_O, "ellipse"), (Qt.Key.Key_A, "arrow"), (Qt.Key.Key_Ccedilla, "line"),
                        (Qt.Key.Key_Udiaeresis, "triangle"), (Qt.Key.Key_T, "text"),
                        (Qt.Key.Key_E, "eraser"), (Qt.Key.Key_M, "spot")):
            with self.subTest(tool=tool):
                key(self.c, k)
                self.assertEqual(self.c.tool, tool)

    def test_ctrl_combinations_win_over_tool_keys(self):
        key(self.c, Qt.Key.Key_P)
        with mock.patch.object(Canvas, "screenshot") as shot:
            key(self.c, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        shot.assert_called_once()
        self.assertEqual(self.c.tool, "pen")  # Ctrl+S akıllı kalemi seçmez
        key(self.c, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.c.tool, "pen")  # tanımsız Ctrl+tuş hiçbir şey yapmaz

    def test_undo_redo_keys(self):
        self.doc.page.add(Stroke("pen", ((0, 0), (5, 5)), "#000000", 2.0))
        key(self.c, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.doc.page.items, [])
        key(self.c, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(len(self.doc.page.items), 1)
        key(self.c, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        key(self.c, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(len(self.doc.page.items), 1)

    def test_digits_pick_palette_colors(self):
        key(self.c, Qt.Key.Key_3)
        self.assertEqual(self.c.color, PALETTE[2])

    def test_escape_closes_panel_first_then_switches_mode(self):
        self.c.toggle_flyout("style", self.c.toolbar.color)
        key(self.c, Qt.Key.Key_Escape)
        self.assertFalse(self.c.is_flyout_open("style"))
        self.assertEqual(self.c.mode, "draw")
        key(self.c, Qt.Key.Key_Escape)
        self.assertEqual(self.c.mode, "pass")

    def test_misc_keys(self):
        key(self.c, Qt.Key.Key_G)
        self.assertFalse(self.c.drawings_visible)
        key(self.c, Qt.Key.Key_K)
        self.assertIsNotNone(self.c.curtain_y)
        key(self.c, Qt.Key.Key_B)
        self.assertEqual(self.doc.board, "beyaz")
        before = self.c.width_value()
        key(self.c, Qt.Key.Key_Plus)
        self.assertGreater(self.c.width_value(), before)

    def test_keys_ignored_in_pass_mode(self):
        self.c.set_mode("pass")
        key(self.c, Qt.Key.Key_H)
        self.assertNotEqual(self.c.tool, "highlighter")


if __name__ == "__main__":
    unittest.main()
