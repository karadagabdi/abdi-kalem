"""Abdi Kalem – tam ekran çizim katmanı."""
from __future__ import annotations

import math
import shutil
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QPoint, QPointF, QProcess, QRect, QRectF, QStandardPaths, Qt, QTimer
from PyQt6.QtGui import (QColor, QCursor, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter,
                         QPainterPath, QPen, QPixmap, QRadialGradient, QRegion)
from PyQt6.QtWidgets import QApplication, QLabel, QPlainTextEdit, QWidget

from . import render
from .layershell import ANCHOR_ALL, KBD_EXCLUSIVE, KBD_NONE, LAYER_OVERLAY, LayerShell
from .model import BOARD_NAMES, BOARDS, Shape, Stroke, Text
from .recognize import recognize
from .settings import PALETTE, SESSION_FILE, WIDTH_RANGES
from .toolbar import (ACCENT, SHAPE_TOOLS, BoardFlyout, Bubble, HelpPanel, MoreFlyout, PresentFlyout,
                      ShapesFlyout, StyleFlyout, Toolbar)

FREEHAND = ("pen", "highlighter", "smart", "fade")
FADE_OUT = 0.7          # kaybolan kalem: solma süresi (sn)
TRAIL_LIFE = 0.55       # lazer izi ömrü (sn)
HOLD_TO_SHAPE = 0.55    # kalemde bekleyince şekle dönüşme (sn)
LASER = QColor("#FF2D2D")
SHOT_TIMEOUT_MS = 10_000  # spectacle bu sürede bitmezse vazgeç


def _k(name: str) -> int:
    return getattr(Qt.Key, name).value


TOOL_KEYS = {
    _k("Key_P"): "pen", _k("Key_H"): "highlighter", _k("Key_S"): "smart", _k("Key_F"): "fade",
    _k("Key_L"): "laser", _k("Key_R"): "rect", _k("Key_O"): "ellipse", _k("Key_A"): "arrow",
    _k("Key_Ccedilla"): "line", _k("Key_Udiaeresis"): "triangle", _k("Key_T"): "text",
    _k("Key_E"): "eraser", _k("Key_M"): "spot",
}


class TextEditor(QPlainTextEdit):
    """Yazı aracı için ekranda açılan kutu. Enter: bitir, Shift+Enter: yeni satır."""

    PAD = 2

    def __init__(self, canvas, color, size):
        super().__init__(canvas)
        self.c = canvas
        self.color = color
        self.size_px = size
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.document().setDocumentMargin(0)
        self.setViewportMargins(0, 0, 0, 0)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.apply_style()
        self.textChanged.connect(self._fit)
        self._fit()

    def apply_style(self):
        self.setFont(render.text_font(self.size_px))
        self.setStyleSheet(
            "QPlainTextEdit { background: rgba(91,140,255,22); border: 1.5px dashed rgba(91,140,255,230);"
            f" border-radius: 6px; padding: {self.PAD}px; color: {self.color}; }}")
        self._fit()

    def text_origin(self) -> QPointF:
        return QPointF(self.viewport().mapTo(self.c, QPoint(0, 0)))

    def _fit(self):
        fm = QFontMetricsF(self.font())
        lines = self.toPlainText().split("\n") or [""]
        w = max(fm.horizontalAdvance(ln) for ln in lines) + self.size_px * 1.2
        h = len(lines) * fm.lineSpacing() + fm.descent()
        self.resize(int(max(w, self.size_px * 3)) + 2 * self.PAD + 6, int(h) + 2 * self.PAD + 6)

    def keyPressEvent(self, e):
        k = e.key()
        if k in (_k("Key_Return"), _k("Key_Enter")) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.c.commit_text()
            return
        if k == _k("Key_Escape"):
            self.c.cancel_text()
            return
        super().keyPressEvent(e)


class Canvas(QWidget):
    def __init__(self, settings, doc, log=print):
        super().__init__(None)
        self.s = settings
        self.doc = doc
        self.log = log
        self.doc.board = self.s.get("board", "seffaf") if self.s.get("board") in BOARDS else "seffaf"
        self.setWindowTitle("Abdi Kalem")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.layer: LayerShell | None = None
        self.mode = "pass"
        self.collapsed = False
        self.drawings_visible = True
        self.curtain_y: float | None = None
        self.cache: QPixmap | None = None
        self.capture_hidden = False
        self._board_before_pass = None

        # canlı durum
        self.live = None
        self.live_tool = None
        self.last_move_t = 0.0
        self.shape_start = self.shape_end = None
        self.erasing = False
        self.erase_last = None
        self.curtain_drag = None
        self.laser_down = False
        self.cursor_pos: QPointF | None = None
        self.fading: list = []      # [öğe, bırakılma zamanı]
        self.trail: list = []       # (x, y, t)
        self.toasts: list = []
        self.text_edit: TextEditor | None = None
        self._erase_page = None     # silginin başladığı sayfa (geri alma tutarlılığı)
        self._capturing = False     # ekran görüntüsü sürüyor mu
        self._hidden_ui: list = []
        self._shot_proc: QProcess | None = None

        self.anim = QTimer(self)
        self.anim.setInterval(16)
        self.anim.timeout.connect(self._tick)
        self.autosave = QTimer(self)
        self.autosave.setInterval(30_000)
        self.autosave.timeout.connect(self.save_session)
        self.autosave.start()

        self.hint = QLabel(self)
        self.hint.setObjectName("hint")
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hint.hide()
        self._hint_target = None
        self.hint_timer = QTimer(self)
        self.hint_timer.setSingleShot(True)
        self.hint_timer.setInterval(380)
        self.hint_timer.timeout.connect(self._show_hint_now)

        self.toolbar = Toolbar(self)
        self.bubble = Bubble(self)
        self.help = HelpPanel(self)
        self.flyouts = {}
        self._input_pending = False
        for w in (self.toolbar, self.bubble, self.help):
            w.installEventFilter(self)

    # ================================================================ başlat
    def start(self, mode: str, collapsed: bool):
        screen = QGuiApplication.primaryScreen()
        self.layer = LayerShell.attach(self, screen)
        if self.layer:
            self.layer.set_layer(LAYER_OVERLAY)
            self.layer.set_anchors(ANCHOR_ALL)
            self.layer.set_exclusive_zone(-1)
            self.layer.set_keyboard(KBD_NONE)
            self.resize(screen.size())
            self.show()
        else:
            self.log("UYARI: layer-shell kullanılamıyor, normal tam ekran pencere açılıyor.")
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                                | Qt.WindowType.Tool)
            self.setGeometry(screen.geometry())
            self.show()
        self.collapsed = collapsed or bool(self.s.get("collapsed"))
        self.toolbar.setVisible(not self.collapsed)
        self.bubble.setVisible(self.collapsed)
        self._place_panels()
        self.set_mode(mode, toast=False)
        self.toolbar.sync()

    # ============================================================ özellikler
    @property
    def tool(self) -> str:
        return self.s["tool"]

    @property
    def color(self) -> str:
        return self.s["color"]

    def width_key(self, tool=None):
        t = tool or self.tool
        if t in SHAPE_TOOLS:
            return "shape"
        return t if t in WIDTH_RANGES else None

    def width_value(self, tool=None):
        k = self.width_key(tool)
        return None if k is None else float(self.s["widths"][k])

    def drawings_shown(self) -> bool:
        return self.drawings_visible and not (self.mode == "pass" and self.s["hide_in_pass"])

    # =============================================================== modlar
    def toggle_mode(self):
        self.set_mode("pass" if self.mode == "draw" else "draw")

    def set_mode(self, mode: str, toast=True):
        if mode == "pass":
            self.commit_text()
            self._cancel_live()
            self.close_flyouts()
            self.help.hide()
            self.trail.clear()
            if self.doc.board != "seffaf":  # opak tahta fare modunda ekranı kapatmasın
                self._board_before_pass = self.doc.board
                self._switch_board("seffaf")
            self.save_session()
        elif self.mode == "pass" and self._board_before_pass:
            self._switch_board(self._board_before_pass)
            self._board_before_pass = None
        self.mode = mode
        if self.layer:
            self.layer.set_keyboard(KBD_EXCLUSIVE if mode == "draw" else KBD_NONE)
        self._apply_input()
        self._update_cursor()
        self.toolbar.sync()
        self.bubble.update()
        if mode == "draw":
            self.activateWindow()
            self.setFocus()
        self.update()
        if toast:
            self.toast("Çizim modu" if mode == "draw" else "Fare modu – bilgisayarı kullanabilirsiniz")

    def _ui_widgets(self):
        ws = [self.toolbar, self.bubble, self.help] + list(self.flyouts.values())
        return [w for w in ws if w.isVisible()]

    def _apply_input(self):
        self._input_pending = False
        wh = self.windowHandle()
        if wh is None:
            return
        if self.mode == "draw":
            wh.setMask(QRegion())  # boş maske = tüm ekran girdi alır
        else:
            reg = QRegion()
            for w in self._ui_widgets():
                reg = reg.united(QRegion(w.geometry()))
            if reg.isEmpty():
                reg = QRegion(0, 0, 1, 1)  # asla boş bırakma (boş = tüm ekran)
            wh.setMask(reg)
        self.update()

    def _schedule_input(self):
        if not self._input_pending:
            self._input_pending = True
            QTimer.singleShot(0, self._apply_input)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self._schedule_input()
        return False

    # ============================================================== araçlar
    def select_tool(self, t: str, from_toolbar=True):
        if from_toolbar and t == self.tool and self.mode == "draw" and t in FREEHAND + ("text", "eraser"):
            btn = self.toolbar.tool_btns.get(t)
            self.toggle_flyout("style", btn or self.toolbar.color)
            self.toolbar.sync()
            return
        self.commit_text()
        self.s["tool"] = t
        if t in SHAPE_TOOLS:
            self.s["last_shape"] = t
        if self.mode != "draw":
            self.set_mode("draw")
        self._update_cursor()
        self.toolbar.sync()
        self._refresh_flyouts()
        self.update()

    def set_color(self, col: str):
        self.s["color"] = QColor(col).name().upper()
        if self.text_edit:
            self.text_edit.color = self.s["color"]
            self.text_edit.apply_style()
        self._update_cursor()
        self.toolbar.color.update()

    def set_width(self, v: float):
        k = self.width_key()
        if k is None:
            return
        self.s.set_width(k, v)
        if self.text_edit and k == "text":
            self.text_edit.size_px = self.s["widths"][k]
            self.text_edit.apply_style()
        self._update_cursor()
        self.toolbar.color.update()

    def _nudge_width(self, sign: int):
        v = self.width_value()
        if v is None:
            return
        step = 1 if v < 10 else 2 if v < 30 else 4
        self.set_width(v + sign * step)
        self.toast(f"{'Yazı boyutu' if self.tool == 'text' else 'Kalınlık'}: {int(self.width_value())} px")
        self._refresh_flyouts()

    # ================================================================= imleç
    def _update_cursor(self):
        if self.mode != "draw":
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        t = self.tool
        if t in FREEHAND:
            w = self.width_value()
            d = int(max(4, min(w, 72)))
            size = d + 6
            pm = QPixmap(size * 2, size * 2)
            pm.setDevicePixelRatio(2)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            c = QColor(self.color)
            if t == "highlighter":
                c.setAlphaF(0.5)
            p.setPen(QPen(QColor(255, 255, 255, 220), 1.2))
            p.setBrush(c)
            p.drawEllipse(QPointF(size / 2, size / 2), d / 2, d / 2)
            p.setPen(QPen(QColor(0, 0, 0, 150), 0.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(size / 2, size / 2), d / 2 + 1.2, d / 2 + 1.2)
            p.end()
            self.setCursor(QCursor(pm, size // 2, size // 2))
        elif t == "eraser":
            d = int(min(self.width_value(), 200))
            size = d + 4
            pm = QPixmap(size * 2, size * 2)
            pm.setDevicePixelRatio(2)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(QColor(255, 255, 255, 40))
            p.setPen(QPen(QColor(0, 0, 0, 160), 1.5))
            p.drawEllipse(QPointF(size / 2, size / 2), d / 2, d / 2)
            p.setPen(QPen(QColor(255, 255, 255, 230), 1, Qt.PenStyle.DashLine))
            p.drawEllipse(QPointF(size / 2, size / 2), d / 2 - 1.5, d / 2 - 1.5)
            p.end()
            self.setCursor(QCursor(pm, size // 2, size // 2))
        elif t in SHAPE_TOOLS:
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif t == "text":
            self.setCursor(Qt.CursorShape.IBeamCursor)
        else:  # lazer, spot
            self.setCursor(Qt.CursorShape.BlankCursor)

    # =========================================================== paneller
    def _place_panels(self):
        W, H = self.width(), self.height()
        tb = self.toolbar
        tb.adjustSize()
        pos = self.s.get("toolbar_pos")
        if pos:
            x = pos[0] * W - tb.width() / 2
            y = pos[1] * H
        else:
            x, y = (W - tb.width()) / 2, H - tb.height() - 28
        self.move_panel(tb, QPoint(int(x), int(y)))
        bp = self.s.get("bubble_pos")
        bx, by = (bp[0] * W, bp[1] * H) if bp else (W - self.bubble.width() - 24, H * 0.62)
        self.move_panel(self.bubble, QPoint(int(bx), int(by)))

    def move_panel(self, w, pt: QPoint):
        x = max(4, min(self.width() - w.width() - 4, pt.x()))
        y = max(4, min(self.height() - w.height() - 4, pt.y()))
        w.move(x, y)

    def panel_moved(self, w):
        W, H = max(1, self.width()), max(1, self.height())
        if w is self.toolbar:
            self.s["toolbar_pos"] = [(w.x() + w.width() / 2) / W, w.y() / H]
        else:
            self.s["bubble_pos"] = [w.x() / W, w.y() / H]

    def center_toolbar(self):
        self.s["toolbar_pos"] = None
        self._place_panels()

    def collapse(self):
        self.close_flyouts()
        self.hide_hint()
        self.collapsed = True
        self.s["collapsed"] = True
        self.toolbar.hide()
        self.bubble.show()
        self.bubble.raise_()

    def expand(self):
        self.collapsed = False
        self.s["collapsed"] = False
        self.bubble.hide()
        self.toolbar.show()
        self._place_panels()
        if self.mode != "draw":
            self.set_mode("draw")

    def _flyout(self, name):
        if name not in self.flyouts:
            cls = {"style": StyleFlyout, "shapes": ShapesFlyout, "board": BoardFlyout,
                   "present": PresentFlyout, "more": MoreFlyout}[name]
            fl = cls(self)
            fl.installEventFilter(self)
            self.flyouts[name] = fl
        return self.flyouts[name]

    def is_flyout_open(self, name) -> bool:
        return name in self.flyouts and self.flyouts[name].isVisible()

    def toggle_flyout(self, name, anchor):
        fl = self._flyout(name)
        if fl.isVisible():
            fl.hide()
            self.toolbar.sync()
            return
        self.close_flyouts()
        self.hide_hint()
        fl.refresh()
        fl.adjustSize()
        a = QRect(anchor.mapTo(self, QPoint(0, 0)), anchor.size())
        tb = self.toolbar.geometry()
        x = max(8, min(self.width() - fl.width() - 8, a.center().x() - fl.width() // 2))
        y = tb.top() - fl.height() - 10
        if y < 8:
            y = tb.bottom() + 10
        fl.move(x, y)
        fl.show()
        fl.raise_()
        self.toolbar.sync()

    def close_flyouts(self):
        changed = False
        for fl in self.flyouts.values():
            if fl.isVisible():
                fl.hide()
                changed = True
        if changed:
            self.toolbar.sync()

    def _refresh_flyouts(self):
        for fl in self.flyouts.values():
            if fl.isVisible():
                fl.refresh()

    def show_hint(self, btn):
        self._hint_target = btn
        if self.hint.isVisible():
            self._show_hint_now()
        else:
            self.hint_timer.start()

    def hide_hint(self):
        self.hint_timer.stop()
        self._hint_target = None
        self.hint.hide()

    def _show_hint_now(self):
        btn = self._hint_target
        if btn is None or not btn.isVisible():
            return
        self.hint.setText(btn.hint)
        self.hint.adjustSize()
        r = QRect(btn.mapTo(self, QPoint(0, 0)), btn.size())
        x = max(4, min(self.width() - self.hint.width() - 4, r.center().x() - self.hint.width() // 2))
        y = r.top() - self.hint.height() - 10
        if y < 4:
            y = r.bottom() + 10
        self.hint.move(x, y)
        self.hint.show()
        self.hint.raise_()

    def show_help(self):
        if self.mode != "draw":
            self.set_mode("draw", toast=False)
        self.help.adjustSize()
        self.help.move((self.width() - self.help.width()) // 2, (self.height() - self.help.height()) // 2)
        self.help.show()
        self.help.raise_()

    # =========================================================== belge
    def _page_changed(self, rebuild=True, switched=False):
        self.doc.dirty = True
        if switched:  # kaybolan çizgiler eski sayfaya aitti
            self.fading.clear()
        if rebuild:
            self.cache = None
        self.toolbar.sync()
        self._refresh_flyouts()
        self.update()

    def _add_item(self, item):
        self.doc.page.add(item)
        self.doc.dirty = True
        if self.cache is not None:
            with render.painting(self.cache) as p:
                render.draw_item(p, item)
        self.update(render.item_bounds(item).toAlignedRect())
        self.toolbar.sync()

    def _finish_pending(self):
        """Sayfa değişmeden önce yarım kalan yazı/çizim/silgiyi tamamlar."""
        self.commit_text()
        self._cancel_live()

    def undo(self):
        self._finish_pending()
        if self.doc.page.do_undo():
            self._page_changed()

    def redo(self):
        self._finish_pending()
        if self.doc.page.do_redo():
            self._page_changed()

    def clear_page(self):
        self._finish_pending()
        self.fading.clear()
        if self.doc.page.clear():
            self._page_changed()
            self.toast("Sayfa temizlendi – Ctrl+Z ile geri alabilirsiniz")

    def toggle_visible(self):
        self.drawings_visible = not self.drawings_visible
        self.toolbar.sync()
        self.update()
        self.toast("Çizimler gösteriliyor" if self.drawings_visible else "Çizimler gizlendi")

    def _switch_board(self, b):
        self._finish_pending()
        self.doc.board = b
        self.s["board"] = b
        self.fading.clear()
        self.cache = None
        self.update()

    def set_board(self, b: str):
        if b == self.doc.board:
            return
        self.commit_text()
        self._switch_board(b)
        self._board_before_pass = None
        # Okunmayan renk seçiliyse düzelt
        light = QColor(self.color).lightnessF()
        if b in render.DARK_BOARDS and light < 0.3:
            self.set_color("#FFFFFF")
        elif b not in render.DARK_BOARDS and b != "seffaf" and light > 0.9:
            self.set_color("#212121")
        if b != "seffaf" and self.mode != "draw":
            self.set_mode("draw", toast=False)
        self.toolbar.sync()
        self._refresh_flyouts()
        i, n = self.doc.page_info()
        self.toast(f"{BOARD_NAMES[b]}" + (f" – sayfa {i}/{n}" if n > 1 else ""))

    def cycle_board(self):
        i = BOARDS.index(self.doc.board)
        self.set_board(BOARDS[(i + 1) % len(BOARDS)])

    def go_page(self, d: int):
        self._finish_pending()
        if self.doc.go_page(d):
            self._page_changed(switched=True)
            i, n = self.doc.page_info()
            self.toast(f"Sayfa {i} / {n}")

    def new_page(self):
        self._finish_pending()
        self.doc.new_page()
        self._page_changed(switched=True)
        i, n = self.doc.page_info()
        self.toast(f"Yeni sayfa {i} / {n}")

    def delete_page(self):
        self._finish_pending()
        if self.doc.delete_page():
            self._page_changed(switched=True)
            i, n = self.doc.page_info()
            self.toast(f"Sayfa silindi – şimdi {i} / {n}")

    def toggle_curtain(self):
        self.curtain_y = None if self.curtain_y is not None else 0.0
        if self.curtain_y is not None and self.mode != "draw":
            self.set_mode("draw", toast=False)
        self.toolbar.sync()
        self.update()

    def save_session(self):
        try:
            if self.doc.dirty:
                self.doc.save(SESSION_FILE)
            self.s.save()
        except Exception as e:  # kayıt hatası uygulamayı durdurmasın
            self.log(f"Oturum kaydedilemedi: {e}")

    def quit_app(self):
        self.commit_text()
        self.save_session()
        QApplication.quit()

    # ============================================================= çizim
    def _rebuild_cache(self):
        dpr = self.devicePixelRatioF()
        pm = QPixmap(max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        with render.painting(pm) as p:
            for it in self.doc.page.items:
                render.draw_item(p, it)
        self.cache = pm

    def resizeEvent(self, e):
        self.cache = None
        self._place_panels()
        if self.help.isVisible():
            self.show_help()
        super().resizeEvent(e)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QRectF(ev.rect())
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(ev.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        full = QRectF(self.rect())
        render.draw_board(p, self.doc.board, full, clip)

        if self.drawings_shown():
            if self.cache is None:
                self._rebuild_cache()
            p.drawPixmap(QPointF(0, 0), self.cache)
            now = time.monotonic()
            fs = self.s["fade_secs"]
            for it, t0 in self.fading:
                age = now - t0
                op = 1.0 if age < fs else max(0.0, 1 - (age - fs) / FADE_OUT)
                render.draw_item(p, it, op)

        if self.live is not None:
            kind = "highlighter" if self.live_tool == "highlighter" else "pen"
            render.draw_points(p, self.live, self.color, self.width_value(self.live_tool), kind)
        if self.shape_start is not None:
            prev = self._preview_shape()
            if prev is not None:
                render.draw_item(p, prev)
        if self.erasing and self.cursor_pos is not None and self.tool != "eraser":
            r = self._eraser_radius()
            p.setPen(QPen(QColor(255, 255, 255, 200), 1.5, Qt.PenStyle.DashLine))
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawEllipse(self.cursor_pos, r, r)

        if self.mode == "draw":
            self._paint_laser(p)
            if self.tool == "spot" and self.cursor_pos is not None:
                self._paint_spot(p, full)
        if self.curtain_y is not None and self.mode == "draw":  # fare modunda ekranı kapatmasın
            self._paint_curtain(p, full)
        if self.mode == "draw" and self.doc.board == "seffaf" and not self.capture_hidden:
            pen = QPen(QColor(91, 140, 255, 150), 3)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(full.adjusted(1.5, 1.5, -1.5, -1.5))
        self._paint_toasts(p)

    def _paint_laser(self, p: QPainter):
        now = time.monotonic()
        if len(self.trail) > 1:
            for i in range(1, len(self.trail)):
                x0, y0, _ = self.trail[i - 1]
                x1, y1, t1 = self.trail[i]
                a = max(0.0, 1 - (now - t1) / TRAIL_LIFE)
                if a <= 0:
                    continue
                for w, alpha in ((16, 0.16), (8, 0.35), (3.5, 1.0)):
                    c = QColor(LASER)
                    c.setAlphaF(alpha * a)
                    p.setPen(QPen(c, w * (0.5 + a / 2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        if self.tool == "laser" and self.cursor_pos is not None:
            g = QRadialGradient(self.cursor_pos, 18)
            g.setColorAt(0, QColor(255, 255, 255, 255))
            g.setColorAt(0.18, QColor(255, 80, 80, 255))
            g.setColorAt(0.45, QColor(255, 45, 45, 140))
            g.setColorAt(1, QColor(255, 45, 45, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(self.cursor_pos, 18, 18)

    def _paint_spot(self, p: QPainter, full: QRectF):
        r = float(self.s["spot_radius"])
        g = QRadialGradient(self.cursor_pos, r + 26)
        g.setColorAt(0, QColor(0, 0, 0, 0))
        g.setColorAt(r / (r + 26), QColor(0, 0, 0, 0))
        g.setColorAt(1, QColor(0, 0, 0, 205))
        p.fillRect(full, g)

    def _curtain_handle(self) -> QRectF:
        return QRectF(0, self.curtain_y, self.width(), 44)

    def _paint_curtain(self, p: QPainter, full: QRectF):
        y = self.curtain_y
        r = QRectF(0, y, full.width(), full.height() - y)
        if r.height() <= 0:
            return
        g = QLinearGradient(0, y, 0, full.height())
        g.setColorAt(0, QColor("#1B1F2A"))
        g.setColorAt(1, QColor("#10131A"))
        p.fillRect(r, g)
        p.setPen(QPen(QColor(255, 255, 255, 25), 1))
        for x in range(0, int(full.width()), 46):  # kumaş kıvrımları
            p.drawLine(QPointF(x, y + 44), QPointF(x, full.height()))
        bar = QRectF(full.width() / 2 - 70, y + 14, 140, 8)
        path = QPainterPath()
        path.addRoundedRect(bar, 4, 4)
        p.fillPath(path, QColor(255, 255, 255, 170))
        if r.height() > 120:
            f = p.font()
            f.setPixelSize(15)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 110))
            p.drawText(QRectF(0, y + 30, full.width(), 30), Qt.AlignmentFlag.AlignCenter,
                       "Perde – tutamaktan aşağı sürükleyin")

    # ------------------------------------------------------------- bildirim
    def toast(self, text: str, at: QPointF | None = None, life=1.5):
        f = self.font()
        f.setPixelSize(14 if at is None else 13)
        f.setWeight(f.Weight.DemiBold)
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(text) + 36
        h = 36 if at is None else 30
        if at is None:
            self.toasts = [t for t in self.toasts if t["at"] is not None]
            rect = QRectF((self.width() - w) / 2, 34, w, h)
        else:
            rect = QRectF(at.x() - w / 2, at.y() - h / 2, w, h)
        self.toasts.append({"text": text, "t0": time.monotonic(), "life": life, "rect": rect, "font": f,
                            "at": at})
        self.update(rect.adjusted(-4, -4, 4, 4).toAlignedRect())
        self._ensure_anim()

    def _paint_toasts(self, p: QPainter):
        now = time.monotonic()
        for t in self.toasts:
            age = now - t["t0"]
            a = 1.0 if age < t["life"] - 0.35 else max(0.0, (t["life"] - age) / 0.35)
            a = min(a, age / 0.12) if age < 0.12 else a
            if a <= 0:
                continue
            path = QPainterPath()
            path.addRoundedRect(t["rect"], t["rect"].height() / 2, t["rect"].height() / 2)
            bg = QColor(18, 20, 27)
            bg.setAlphaF(0.92 * a)
            p.fillPath(path, bg)
            border = QColor(ACCENT)
            border.setAlphaF(0.7 * a)
            p.setPen(QPen(border, 1.2))
            p.drawPath(path)
            fg = QColor("#FFFFFF")
            fg.setAlphaF(a)
            p.setPen(fg)
            p.setFont(t["font"])
            p.drawText(t["rect"], Qt.AlignmentFlag.AlignCenter, t["text"])

    # ------------------------------------------------------------ animasyon
    def _ensure_anim(self):
        if not self.anim.isActive():
            self.anim.start()

    def _tick(self):
        now = time.monotonic()
        dirty = QRegion()
        active = False
        fs = self.s["fade_secs"]
        keep = []
        for it, t0 in self.fading:
            age = now - t0
            if age >= fs:
                dirty = dirty.united(QRegion(render.item_bounds(it).toAlignedRect()))
            if age < fs + FADE_OUT:
                keep.append([it, t0])
                active = True
        self.fading = keep
        if self.trail:
            xs = [x for x, _, _ in self.trail]
            ys = [y for _, y, _ in self.trail]
            dirty = dirty.united(QRegion(QRectF(min(xs) - 14, min(ys) - 14, max(xs) - min(xs) + 28,
                                                max(ys) - min(ys) + 28).toAlignedRect()))
            self.trail = [t for t in self.trail if now - t[2] < TRAIL_LIFE]
            if self.trail or self.laser_down:
                active = True
        live_toasts = []
        for t in self.toasts:
            dirty = dirty.united(QRegion(t["rect"].adjusted(-4, -4, 4, 4).toAlignedRect()))
            if now - t["t0"] < t["life"]:
                live_toasts.append(t)
                active = True
        self.toasts = live_toasts
        if not dirty.isEmpty():
            self.update(dirty)
        if not active:
            self.anim.stop()

    # ============================================================== fare
    def _close_overlays(self) -> bool:
        closed = False
        if self.help.isVisible():
            self.help.hide()
            closed = True
        if any(fl.isVisible() for fl in self.flyouts.values()):
            self.close_flyouts()
            closed = True
        return closed

    def mousePressEvent(self, e):
        if self.mode != "draw":
            return
        pos = e.position()
        self.cursor_pos = pos
        self.hide_hint()
        if self._close_overlays():
            return
        if self.text_edit:
            self.commit_text()
            return
        if self.curtain_y is not None and self._curtain_handle().contains(pos):
            self.curtain_drag = pos.y() - self.curtain_y
            return
        if e.button() == Qt.MouseButton.RightButton:
            self._begin_erase(pos)
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        t = self.tool
        if t in FREEHAND:
            self.live = [(pos.x(), pos.y())]
            self.live_tool = t
            self.last_move_t = time.monotonic()
            self.update(render.points_bounds(self.live, self.width_value(t)).toAlignedRect())
        elif t in SHAPE_TOOLS:
            self.shape_start = self.shape_end = pos
        elif t == "eraser":
            self._begin_erase(pos)
        elif t == "text":
            self._start_text(pos)
        elif t == "laser":
            self.laser_down = True
            self.trail.append((pos.x(), pos.y(), time.monotonic()))
            self._ensure_anim()

    def mouseMoveEvent(self, e):
        pos = e.position()
        old = self.cursor_pos
        self.cursor_pos = pos
        if self.mode != "draw":
            return
        if self.curtain_drag is not None:
            prev = self.curtain_y
            self.curtain_y = max(0.0, min(self.height() - 8.0, pos.y() - self.curtain_drag))
            top = min(prev, self.curtain_y)
            self.update(QRect(0, int(top) - 2, self.width(), int(abs(prev - self.curtain_y)) + 80))
            return
        if self.live is not None:
            lx, ly = self.live[-1]
            if math.hypot(pos.x() - lx, pos.y() - ly) >= 1.0:
                self.live.append((pos.x(), pos.y()))
                self.last_move_t = time.monotonic()
                self.update(render.points_bounds(self.live[-4:], self.width_value(self.live_tool)).toAlignedRect())
            return
        if self.shape_start is not None:
            before = self._preview_bounds()
            self.shape_end = pos
            after = self._preview_bounds()
            self.update(QRegion(before).united(QRegion(after)))
            return
        if self.erasing:
            self._erase_to(pos)
            return
        t = self.tool
        if t == "laser":
            if self.laser_down:
                self.trail.append((pos.x(), pos.y(), time.monotonic()))
                self._ensure_anim()
            for q in (old, pos):
                if q is not None:
                    self.update(QRectF(q.x() - 20, q.y() - 20, 40, 40).toAlignedRect())
        elif t == "spot":
            r = self.s["spot_radius"] + 30
            for q in (old, pos):
                if q is not None:
                    self.update(QRectF(q.x() - r, q.y() - r, 2 * r, 2 * r).toAlignedRect())
            if old is None:
                self.update()

    def mouseReleaseEvent(self, e):
        if self.curtain_drag is not None:
            self.curtain_drag = None
            return
        if self.live is not None and e.button() == Qt.MouseButton.LeftButton:
            self._finish_freehand()
        elif self.shape_start is not None and e.button() == Qt.MouseButton.LeftButton:
            self._finish_shape()
        elif self.erasing:
            self._end_erase()
        self.laser_down = False

    def leaveEvent(self, e):
        if self.tool in ("laser", "spot") and self.cursor_pos is not None:
            self.cursor_pos = None
            self.update()

    def wheelEvent(self, e):
        if self.mode != "draw":
            return
        d = 1 if e.angleDelta().y() > 0 else -1
        if self.tool == "spot":
            self.s.set("spot_radius", self.s["spot_radius"] + d * 15)
            self.update()
        else:
            self._nudge_width(d)

    def _cancel_live(self):
        self.live = None
        self.shape_start = self.shape_end = None
        if self.erasing:
            self._end_erase()
        self.curtain_drag = None
        self.laser_down = False

    # ---------------------------------------------------------- serbest çizim
    def _finish_freehand(self):
        pts, tool = self.live, self.live_tool
        self.live = None
        now = time.monotonic()
        w = self.width_value(tool)
        dirty = render.points_bounds(pts, w).toAlignedRect()
        held = tool == "pen" and len(pts) > 8 and now - self.last_move_t > HOLD_TO_SHAPE
        if tool == "smart" or held:
            res = recognize(pts)
            if res:
                item = Shape(res["kind"], tuple(tuple(p) for p in res["points"]), self.color, w, False)
                self.update(dirty)
                self._add_item(item)
                b = render.item_bounds(item)
                self.toast(res["label"], at=QPointF(b.center().x(), b.top() - 6), life=0.9)
                return
        stroke = Stroke("highlighter" if tool == "highlighter" else "pen", tuple(pts), self.color, w)
        if tool == "fade":
            self.fading.append([stroke, now])
            self._ensure_anim()
            self.update(dirty)
            return
        self._add_item(stroke)
        self.update(dirty)

    # ----------------------------------------------------------------- şekil
    def _preview_shape(self):
        if self.shape_start is None or self.shape_end is None:
            return None
        a, b = self.shape_start, self.shape_end
        if math.hypot(b.x() - a.x(), b.y() - a.y()) < 3:
            return None
        x1, y1, x2, y2 = a.x(), a.y(), b.x(), b.y()
        t = self.tool
        shift = bool(QGuiApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        if shift:
            if t in ("line", "arrow"):
                ang = math.atan2(y2 - y1, x2 - x1)
                ang = round(ang / (math.pi / 4)) * (math.pi / 4)
                ln = math.hypot(x2 - x1, y2 - y1)
                x2, y2 = x1 + ln * math.cos(ang), y1 + ln * math.sin(ang)
            else:
                d = max(abs(x2 - x1), abs(y2 - y1))
                x2 = x1 + math.copysign(d, x2 - x1 or 1)
                y2 = y1 + math.copysign(d, y2 - y1 or 1)
        w = self.width_value()
        fill = bool(self.s["fill"])
        if t == "triangle":
            top, bot = (min(y1, y2), max(y1, y2)) if y2 >= y1 else (max(y1, y2), min(y1, y2))
            pts = ((x1 + (x2 - x1) / 2, top), (max(x1, x2), bot), (min(x1, x2), bot))
            return Shape("polygon", pts, self.color, w, fill)
        return Shape(t, ((x1, y1), (x2, y2)), self.color, w, fill)

    def _preview_bounds(self) -> QRect:
        s = self._preview_shape()
        if s is None:
            p = self.shape_start or QPointF()
            return QRect(int(p.x()) - 4, int(p.y()) - 4, 8, 8)
        return render.item_bounds(s).toAlignedRect().adjusted(-2, -2, 2, 2)

    def _finish_shape(self):
        item = self._preview_shape()
        dirty = self._preview_bounds()
        self.shape_start = self.shape_end = None
        self.update(dirty)
        if item is not None:
            self._add_item(item)

    # ----------------------------------------------------------------- silgi
    def _eraser_radius(self) -> float:
        return float(self.s["widths"]["eraser"]) / 2

    def _begin_erase(self, pos: QPointF):
        self.erasing = True
        self._erase_page = self.doc.page
        self._erase_page.begin_edit()
        self.erase_last = pos
        self._erase_at(pos)

    def _erase_to(self, pos: QPointF):
        a = self.erase_last or pos
        r = self._eraser_radius()
        d = math.hypot(pos.x() - a.x(), pos.y() - a.y())
        n = max(1, int(d / max(2.0, r * 0.5)))
        for i in range(1, n + 1):
            t = i / n
            self._erase_at(QPointF(a.x() + (pos.x() - a.x()) * t, a.y() + (pos.y() - a.y()) * t))
        self.erase_last = pos
        if self.tool != "eraser":  # sağ tık silgisi: daireyi çiz
            r2 = r + 4
            self.update(QRectF(a.x() - r2, a.y() - r2, 2 * r2, 2 * r2).toAlignedRect()
                        .united(QRectF(pos.x() - r2, pos.y() - r2, 2 * r2, 2 * r2).toAlignedRect()))

    def _erase_at(self, pos: QPointF):
        r = self._eraser_radius()
        x, y = pos.x(), pos.y()
        hit = QRectF(x - r, y - r, 2 * r, 2 * r)
        page = self.doc.page
        partial = self.s["eraser_mode"] == "parca"
        new, changed = [], False
        for it in page.items:
            if not render.item_bounds(it).intersects(hit):
                new.append(it)
                continue
            if partial and isinstance(it, Stroke):
                parts = render.erase_stroke(it, x, y, r)
                if parts is None:
                    new.append(it)
                else:
                    new.extend(parts)
                    changed = True
            elif render.item_hit(it, x, y, r):
                changed = True
            else:
                new.append(it)
        # kaybolan çizgiler de silinebilsin
        before = len(self.fading)
        self.fading = [f for f in self.fading if not render.item_hit(f[0], x, y, r)]
        if changed:
            page.items = new
            self._page_changed()
        elif len(self.fading) != before:
            self.update()

    def _end_erase(self):
        self.erasing = False
        self.erase_last = None
        if self._erase_page is not None:
            self._erase_page.end_edit()
            self._erase_page = None
        self.toolbar.sync()
        self.update()

    # ----------------------------------------------------------------- yazı
    def _start_text(self, pos: QPointF):
        size = self.width_value("text")
        ed = TextEditor(self, self.color, size)
        fm = QFontMetricsF(render.text_font(size))
        ed.move(int(pos.x() - TextEditor.PAD - 2), int(pos.y() - fm.ascent() * 0.7 - TextEditor.PAD - 2))
        ed.show()
        ed.setFocus()
        self.text_edit = ed

    def commit_text(self):
        ed = self.text_edit
        if ed is None:
            return
        self.text_edit = None
        txt = ed.toPlainText().rstrip()
        org = ed.text_origin()
        ed.hide()
        ed.deleteLater()
        if txt.strip():
            self._add_item(Text((org.x(), org.y()), txt, ed.color, ed.size_px))
        self.setFocus()

    def cancel_text(self):
        ed = self.text_edit
        if ed is None:
            return
        self.text_edit = None
        ed.hide()
        ed.deleteLater()
        self.setFocus()

    # =============================================================== klavye
    def keyPressEvent(self, e):
        if self.mode != "draw":
            return
        k = e.key()
        mods = e.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if k == _k("Key_Escape"):
            if self._close_overlays():
                return
            if self.live is not None or self.shape_start is not None:
                self._cancel_live()
                self.update()
                return
            self.set_mode("pass")
        elif k == _k("Key_Shift"):
            if self.shape_start is not None:
                self.update()
        elif ctrl and k == _k("Key_Z"):
            self.redo() if shift else self.undo()
        elif ctrl and k == _k("Key_Y"):
            self.redo()
        elif ctrl and k == _k("Key_S"):
            self.screenshot()
        elif k == _k("Key_Delete"):
            self.clear_page()
        elif k == _k("Key_PageDown"):
            self.go_page(1)
        elif k == _k("Key_PageUp"):
            self.go_page(-1)
        elif k in (_k("Key_F1"), _k("Key_Question")):
            self.help.hide() if self.help.isVisible() else self.show_help()
        elif ctrl:
            return
        elif k in TOOL_KEYS:
            self.select_tool(TOOL_KEYS[k], from_toolbar=False)
        elif _k("Key_1") <= k <= _k("Key_9"):
            self.set_color(PALETTE[k - _k("Key_1")])
            self._refresh_flyouts()
        elif k in (_k("Key_Plus"), _k("Key_Equal"), _k("Key_Asterisk")):
            self._nudge_width(1)
        elif k in (_k("Key_Minus"), _k("Key_Underscore")):
            self._nudge_width(-1)
        elif k == _k("Key_G"):
            self.toggle_visible()
        elif k == _k("Key_B"):
            self.cycle_board()
        elif k == _k("Key_K"):
            self.toggle_curtain()

    def keyReleaseEvent(self, e):
        if e.key() == _k("Key_Shift") and self.shape_start is not None:
            self.update()

    # ======================================================= ekran görüntüsü
    def _pictures_dir(self) -> Path:
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        d = Path(base or Path.home()) / "Abdi Kalem"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _set_capture_hidden(self, hidden: bool):
        self.capture_hidden = hidden
        if hidden:
            self.hide_hint()
            self._hidden_ui = self._ui_widgets()
            for w in self._hidden_ui:
                w.hide()
            self.toasts.clear()
        else:
            for w in self._hidden_ui:
                w.show()
            self._hidden_ui = []
        self.update()

    def screenshot(self):
        if self._capturing:  # önceki çekim bitmeden ikinci çağrı yok sayılır
            return
        self._capturing = True
        self.commit_text()
        path = self._pictures_dir() / time.strftime("ekran_%Y-%m-%d_%H-%M-%S.png")
        spectacle = shutil.which("spectacle")
        self._set_capture_hidden(True)
        if not spectacle:
            QTimer.singleShot(60, lambda: self._shot_done(path, False))
            return

        def run():
            proc = QProcess(self)
            proc.finished.connect(lambda code, _st: self._shot_done(path, code == 0 and path.exists()))
            proc.errorOccurred.connect(lambda _e: self._shot_done(path, False))
            proc.start(spectacle, ["-b", "-n", "-f", "-o", str(path)])
            self._shot_proc = proc
            QTimer.singleShot(SHOT_TIMEOUT_MS, lambda: self._shot_done(path, False))
        QTimer.singleShot(220, run)

    def _shot_done(self, path: Path, ok: bool):
        if not self._capturing:  # zaman aşımı ve bitiş sinyalinden yalnızca ilki işlenir
            return
        self._capturing = False
        proc, self._shot_proc = self._shot_proc, None
        if proc is not None:
            if proc.state() != QProcess.ProcessState.NotRunning:
                proc.kill()
            proc.deleteLater()
        self._set_capture_hidden(False)
        if not ok:  # yedek: yalnızca çizimleri kaydet
            self.render_image().save(str(path))
            self.toast(f"Çizim kaydedildi: Resimler/Abdi Kalem/{path.name}", life=2.6)
        else:
            self.toast(f"Ekran görüntüsü kaydedildi: Resimler/Abdi Kalem/{path.name}", life=2.6)

    def render_image(self) -> QImage:
        dpr = self.devicePixelRatioF()
        img = QImage(int(self.width() * dpr), int(self.height() * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        with render.painting(img) as p:
            render.draw_board(p, self.doc.board, QRectF(self.rect()))
            for it in self.doc.page.items:
                render.draw_item(p, it)
        return img

    def export_png(self):
        path = self._pictures_dir() / time.strftime("cizim_%Y-%m-%d_%H-%M-%S.png")
        self.render_image().save(str(path))
        self.toast(f"Kaydedildi: Resimler/Abdi Kalem/{path.name}", life=2.6)

    # ================================================================== IPC
    def handle_command(self, cmd: str):
        cmd = cmd.strip()
        if cmd == "toggle":
            self.toggle_mode()
        elif cmd == "draw":
            self.set_mode("draw")
        elif cmd == "pass":
            self.set_mode("pass")
        elif cmd == "show":
            self.expand()
        elif cmd == "quit":
            self.quit_app()
        elif cmd == "undo":
            self.undo()
        elif cmd == "clear":
            self.clear_page()
