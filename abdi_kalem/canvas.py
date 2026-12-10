"""Abdi Kalem – tam ekran çizim katmanı.

``Canvas`` modları (çizim/fare), araçların fare ve klavye olaylarını ve belge
komutlarını yönetir. Çizimin kendisi ``render``'da, geçici katmanlar
``overlays``'te, ekran görüntüsü ``capture``'da, araç çubuğu ve paneller
``toolbar`` / ``panels`` içindedir.
"""
from __future__ import annotations

import math
import time
from typing import NamedTuple

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import (QColor, QCursor, QFontMetricsF, QGuiApplication, QImage, QPainter, QPen, QPixmap,
                         QRegion)
from PyQt6.QtWidgets import QApplication, QLabel, QPlainTextEdit, QWidget

from . import geometry, overlays, render, theme, tools
from .capture import ScreenCapture
from .layershell import ANCHOR_ALL, KBD_EXCLUSIVE, KBD_NONE, LAYER_OVERLAY, LayerShell
from .model import BOARD_NAMES, BOARDS, Shape, Stroke, Text
from .panels import FLYOUTS, HelpPanel
from .recognize import recognize
from .settings import PALETTE, SESSION_FILE
from .toolbar import Bubble, Toolbar

FRAME_MS = 16                # animasyon karesi (~60 fps)
AUTOSAVE_MS = 30_000
HINT_DELAY_MS = 380
FADE_OUT = 0.7               # kaybolan kalem: solma süresi (sn)
HOLD_TO_SHAPE = 0.55         # kalemde bu kadar bekleyip bırakınca şekle dönüşür (sn)
MIN_SHAPE_DRAG = 3           # bundan kısa sürükleme şekil çizmez (px)
MIN_STROKE_STEP = 1.0        # kalemde yeni nokta için en az hareket (px)
POPUP_GAP = 10               # panel/ipucu ile düğme arası
EDGE = 4                     # panellerin ekran kenarına en yakın konumu
TOOLBAR_BOTTOM_GAP = 28
BUBBLE_DEFAULT = (24, 0.62)  # sağ kenardan boşluk (px), yükseklik oranı
DRAW_FRAME_WIDTH = 3         # çizim modunu gösteren ekran çerçevesi
SPOT_STEP = 15
CURSOR_MAX_DOT = 72
CURSOR_MAX_RING = 200
SHAPE_LABEL_LIFE = 0.9
CURTAIN_MIN_VISIBLE = 8.0    # perde en aşağıda bile bu kadar görünür kalır (px)
PREVIEW_PAD = 4              # şekil önizlemesinin yeniden çizim payı (px)
ERASE_STEP = 0.5             # hızlı silgi hareketinde ara adım: yarıçapın bu oranı
ERASE_MIN_STEP = 2.0

K = Qt.Key


def _key(k: Qt.Key) -> int:
    return k.value


class FadingStroke(NamedTuple):
    item: Stroke
    released: float


def fade_opacity(age: float, hold: float) -> float:
    """Kaybolan kalem: ``hold`` saniye tam görünür, sonra ``FADE_OUT`` içinde söner."""
    return 1.0 if age < hold else max(0.0, 1 - (age - hold) / FADE_OUT)


def input_region(mode: str, rects) -> QRegion:
    """Pencerenin fare girdisi alacağı bölge.

    Çizim modunda boş bölge döner; Qt'de boş maske *tüm ekran* demektir.
    Fare modunda yalnızca arayüz parçaları girdi alır ve bölge asla boş
    bırakılmaz – yoksa tüm ekran yine girdi alır ve kullanıcı kilitlenir.
    """
    if mode == "draw":
        return QRegion()
    region = QRegion()
    for r in rects:
        region = region.united(QRegion(r))
    return region if not region.isEmpty() else QRegion(0, 0, 1, 1)


def popup_position(size: QSize, anchor: QRect, screen: QSize, gap: int = POPUP_GAP, edge: int = EDGE) -> QPoint:
    """Paneli ``anchor``'un üstüne ortalar; üstte yer yoksa altına koyar."""
    x = max(edge, min(screen.width() - size.width() - edge, anchor.center().x() - size.width() // 2))
    y = anchor.top() - size.height() - gap
    if y < edge:
        y = anchor.bottom() + gap
    return QPoint(x, y)


class TextEditor(QPlainTextEdit):
    """Yazı aracı için ekranda açılan kutu. Enter: bitir, Shift+Enter: yeni satır."""

    PAD = 2

    def __init__(self, canvas, color, size):
        super().__init__(canvas)
        self.canvas = canvas
        self.color = color
        self.size_px = size
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.document().setDocumentMargin(0)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.textChanged.connect(self._fit)
        self.apply_style()

    def apply_style(self):
        self.setFont(render.text_font(self.size_px))
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: rgba{(*theme.ACCENT_RGB, 22)}; border: 1.5px dashed {theme.ACCENT};"
            f" border-radius: 6px; padding: {self.PAD}px; color: {self.color}; }}")
        self._fit()

    def text_origin(self) -> QPointF:
        return QPointF(self.viewport().mapTo(self.canvas, QPoint(0, 0)))

    def _fit(self):
        fm = QFontMetricsF(self.font())
        lines = self.toPlainText().split("\n")
        w = max(fm.horizontalAdvance(line) for line in lines) + self.size_px * 1.2
        h = len(lines) * fm.lineSpacing() + fm.descent()
        frame = 2 * self.PAD + 6
        self.resize(int(max(w, self.size_px * 3)) + frame, int(h) + frame)

    def keyPressEvent(self, e):
        enter = e.key() in (_key(K.Key_Return), _key(K.Key_Enter))
        if enter and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.canvas.commit_text()
        elif e.key() == _key(K.Key_Escape):
            self.canvas.cancel_text()
        else:
            super().keyPressEvent(e)


class Canvas(QWidget):
    def __init__(self, settings, doc, log=print):
        super().__init__(None)
        self.settings = settings
        self.doc = doc
        self.log = log
        self.setWindowTitle("Abdi Kalem")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.layer: LayerShell | None = None
        self.mode = "pass"
        self.collapsed = False
        self.drawings_visible = True
        self.curtain_y: float | None = None
        self.capture_hidden = False
        self._cache: QPixmap | None = None
        self._board_before_pass: str | None = None
        self._hidden_ui: list = []
        self._input_pending = False

        # sürmekte olan işlem
        self._live: list | None = None          # kalem noktaları
        self._live_tool: str | None = None
        self._last_move = 0.0
        self._shape_start: QPointF | None = None
        self._shape_end: QPointF | None = None
        self._erasing = False
        self._erase_page = None                 # silginin başladığı sayfa (geri alma tutarlılığı)
        self._erase_last: QPointF | None = None
        self._curtain_drag: float | None = None
        self._laser_down = False
        self._cursor_pos: QPointF | None = None
        self.text_edit: TextEditor | None = None

        # geçici katmanlar
        self.fading: list[FadingStroke] = []
        self.trail = overlays.LaserTrail()
        self.toasts = overlays.Toasts()

        self.capture = ScreenCapture(self)
        self._anim = self._timer(FRAME_MS, self._tick)
        self._autosave = self._timer(AUTOSAVE_MS, self.save_session)
        self._autosave.start()
        self._hint_timer = self._timer(HINT_DELAY_MS, self._show_hint_now, single=True)
        self._hint_target = None
        self.hint = QLabel(self)
        self.hint.setObjectName("hint")
        self.hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hint.hide()

        self.toolbar = Toolbar(self)
        self.bubble = Bubble(self)
        self.help = HelpPanel(self)
        self.flyouts: dict = {}
        for w in (self.toolbar, self.bubble, self.help):
            w.installEventFilter(self)

        self._build_command_maps()

    def _build_command_maps(self):
        """IPC komutları ve klavye kısayolları (öncelik sırası keyPressEvent'te)."""
        self._commands = {
            "toggle": self.toggle_mode, "draw": lambda: self.set_mode("draw"),
            "pass": lambda: self.set_mode("pass"), "show": self.expand, "quit": self.quit_app,
            "undo": self.undo, "clear": self.clear_page,
        }
        self._ctrl_keys = {_key(K.Key_Z): self.undo, _key(K.Key_Y): self.redo, _key(K.Key_S): self.screenshot}
        self._plain_keys = {
            _key(K.Key_Delete): self.clear_page,
            _key(K.Key_PageDown): lambda: self.go_page(1),
            _key(K.Key_PageUp): lambda: self.go_page(-1),
            _key(K.Key_G): self.toggle_visible,
            _key(K.Key_B): self.cycle_board,
            _key(K.Key_K): self.toggle_curtain,
        }
        for k in (K.Key_F1, K.Key_Question):
            self._plain_keys[_key(k)] = self.toggle_help
        for k in (K.Key_Plus, K.Key_Equal, K.Key_Asterisk):
            self._plain_keys[_key(k)] = lambda: self._nudge_width(1)
        for k in (K.Key_Minus, K.Key_Underscore):
            self._plain_keys[_key(k)] = lambda: self._nudge_width(-1)

    def _timer(self, interval: int, slot, single: bool = False) -> QTimer:
        t = QTimer(self)
        t.setInterval(interval)
        t.setSingleShot(single)
        t.timeout.connect(slot)
        return t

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
        else:
            self.log("UYARI: layer-shell kullanılamıyor, normal tam ekran pencere açılıyor.")
            self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                                | Qt.WindowType.Tool)
            self.setGeometry(screen.geometry())
        self.show()
        self.collapsed = collapsed or self.settings["collapsed"]
        self.toolbar.setVisible(not self.collapsed)
        self.bubble.setVisible(self.collapsed)
        self._place_panels()
        self.set_mode(mode, toast=False)

    # ======================================================== okunan durum
    @property
    def tool(self) -> str:
        return self.settings["tool"]

    @property
    def color(self) -> str:
        return self.settings["color"]

    @property
    def fill(self) -> bool:
        return self.settings["fill"]

    @property
    def fade_secs(self) -> int:
        return self.settings["fade_secs"]

    @property
    def eraser_mode(self) -> str:
        return self.settings["eraser_mode"]

    @property
    def hide_in_pass(self) -> bool:
        return self.settings["hide_in_pass"]

    @property
    def board(self) -> str:
        return self.doc.board

    @property
    def curtain_active(self) -> bool:
        return self.curtain_y is not None

    @property
    def can_undo(self) -> bool:
        return bool(self.doc.page.undo)

    @property
    def can_redo(self) -> bool:
        return bool(self.doc.page.redo)

    @property
    def page_has_items(self) -> bool:
        return bool(self.doc.page.items)

    def page_info(self) -> tuple[int, int]:
        return self.doc.page_info()

    def width_key(self, tool: str | None = None) -> str | None:
        return tools.tool(tool or self.tool).width_key

    def width_value(self, tool: str | None = None) -> float | None:
        key = self.width_key(tool)
        return None if key is None else float(self.settings["widths"][key])

    def drawings_shown(self) -> bool:
        return self.drawings_visible and not (self.mode == "pass" and self.hide_in_pass)

    # ====================================================== ayar değiştirme
    def select_tool(self, tool_id: str, from_toolbar: bool = True):
        """Aracı seçer. Araç çubuğunda seçili araca yeniden tıklamak ayar panelini açar."""
        spec = tools.tool(tool_id)
        if from_toolbar and tool_id == self.tool and self.mode == "draw" and spec.width_key:
            self.toggle_flyout("style", self.toolbar.tool_buttons.get(tool_id, self.toolbar.color))
            return
        self.commit_text()
        self.settings.set("tool", tool_id)
        if self.mode != "draw":
            self.set_mode("draw")
        self._update_cursor()
        self._ui_changed()
        self.update()

    def set_color(self, color: str):
        self.settings.set("color", color)
        if self.text_edit:
            self.text_edit.color = self.color
            self.text_edit.apply_style()
        self._update_cursor()
        self._ui_changed()

    def set_width(self, value: float):
        key = self.width_key()
        if key is None:
            return
        self.settings.set_width(key, value)
        if self.text_edit and key == "text":
            self.text_edit.size_px = self.width_value()
            self.text_edit.apply_style()
        self._update_cursor()
        self._ui_changed()

    def set_fill(self, on: bool):
        self.settings.set("fill", on)

    def set_fade_secs(self, secs: int):
        self.settings.set("fade_secs", secs)

    def set_eraser_mode(self, mode: str):
        self.settings.set("eraser_mode", mode)
        self._ui_changed()

    def set_hide_in_pass(self, on: bool):
        self.settings.set("hide_in_pass", on)
        self.update()

    def _nudge_width(self, sign: int):
        value = self.width_value()
        if value is None:
            return
        step = 1 if value < 10 else 2 if value < 30 else 4
        self.set_width(value + sign * step)
        label = "Yazı boyutu" if self.tool == "text" else "Kalınlık"
        self.toast(f"{label}: {int(self.width_value())} px")

    # =============================================================== modlar
    def toggle_mode(self):
        self.set_mode("pass" if self.mode == "draw" else "draw")

    def set_mode(self, mode: str, toast: bool = True):
        if mode == "pass":
            self._finish_pending()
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
        self._ui_changed()
        if mode == "draw":
            self.activateWindow()
            self.setFocus()
        self.update()
        if toast:
            self.toast("Çizim modu" if mode == "draw" else "Fare modu – bilgisayarı kullanabilirsiniz")

    def _ui_widgets(self) -> list[QWidget]:
        widgets = [self.toolbar, self.bubble, self.help, *self.flyouts.values()]
        return [w for w in widgets if w.isVisible()]

    def _apply_input(self):
        self._input_pending = False
        if self.windowHandle() is not None:
            self.windowHandle().setMask(input_region(self.mode, [w.geometry() for w in self._ui_widgets()]))
        self.update()

    def _schedule_input(self):
        if not self._input_pending:
            self._input_pending = True
            QTimer.singleShot(0, self._apply_input)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
            self._schedule_input()
        return False

    def _ui_changed(self):
        """Durum değişince araç çubuğu, açık paneller ve balon tek yerden güncellenir."""
        self.toolbar.sync()
        for fl in self.flyouts.values():
            if fl.isVisible():
                fl.refresh()
        self.bubble.update()

    # ================================================================= imleç
    def _update_cursor(self):
        if self.mode != "draw":
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        kind = tools.tool(self.tool).cursor
        if kind == "dot":
            self.setCursor(self._pixmap_cursor(int(max(4, min(self.width_value(), CURSOR_MAX_DOT))), self._paint_dot))
        elif kind == "ring":
            self.setCursor(self._pixmap_cursor(int(min(self.width_value(), CURSOR_MAX_RING)), self._paint_ring))
        else:
            self.setCursor({"cross": Qt.CursorShape.CrossCursor, "ibeam": Qt.CursorShape.IBeamCursor,
                            "blank": Qt.CursorShape.BlankCursor}[kind])

    @staticmethod
    def _pixmap_cursor(diameter: int, paint) -> QCursor:
        size = diameter + 6
        pm = QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        with render.painting(pm) as p:
            paint(p, QPointF(size / 2, size / 2), diameter / 2)
        return QCursor(pm, size // 2, size // 2)

    def _paint_dot(self, p: QPainter, center: QPointF, radius: float):
        alpha = 0.5 if self.tool == "highlighter" else 1.0
        p.setPen(QPen(QColor(255, 255, 255, 220), 1.2))
        p.setBrush(render.with_alpha(self.color, alpha))
        p.drawEllipse(center, radius, radius)
        p.setPen(QPen(QColor(0, 0, 0, 150), 0.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(center, radius + 1.2, radius + 1.2)

    @staticmethod
    def _paint_ring(p: QPainter, center: QPointF, radius: float):
        p.setBrush(QColor(255, 255, 255, 40))
        p.setPen(QPen(QColor(0, 0, 0, 160), 1.5))
        p.drawEllipse(center, radius, radius)
        p.setPen(QPen(QColor(255, 255, 255, 230), 1, Qt.PenStyle.DashLine))
        p.drawEllipse(center, radius - 1.5, radius - 1.5)

    # =========================================================== paneller
    def _place_panels(self):
        W, H = self.width(), self.height()
        self.toolbar.adjustSize()
        pos = self.settings["toolbar_pos"]
        if pos:
            x, y = pos[0] * W - self.toolbar.width() / 2, pos[1] * H
        else:
            x, y = (W - self.toolbar.width()) / 2, H - self.toolbar.height() - TOOLBAR_BOTTOM_GAP
        self.move_panel(self.toolbar, QPoint(int(x), int(y)))
        pos = self.settings["bubble_pos"]
        gap, rel_y = BUBBLE_DEFAULT
        x, y = (pos[0] * W, pos[1] * H) if pos else (W - self.bubble.width() - gap, H * rel_y)
        self.move_panel(self.bubble, QPoint(int(x), int(y)))

    def move_panel(self, w: QWidget, pt: QPoint):
        w.move(max(EDGE, min(self.width() - w.width() - EDGE, pt.x())),
               max(EDGE, min(self.height() - w.height() - EDGE, pt.y())))

    def panel_moved(self, w: QWidget):
        W, H = max(1, self.width()), max(1, self.height())
        if w is self.toolbar:
            self.settings.set("toolbar_pos", [(w.x() + w.width() / 2) / W, w.y() / H])
        else:
            self.settings.set("bubble_pos", [w.x() / W, w.y() / H])

    def center_toolbar(self):
        self.settings.set("toolbar_pos", None)
        self._place_panels()

    def collapse(self):
        self.close_flyouts()
        self.hide_hint()
        self.collapsed = True
        self.settings.set("collapsed", True)
        self.toolbar.hide()
        self.bubble.show()
        self.bubble.raise_()

    def expand(self):
        self.collapsed = False
        self.settings.set("collapsed", False)
        self.bubble.hide()
        self.toolbar.show()
        self._place_panels()
        if self.mode != "draw":
            self.set_mode("draw")

    def is_flyout_open(self, name: str) -> bool:
        return name in self.flyouts and self.flyouts[name].isVisible()

    def toggle_flyout(self, name: str, anchor: QWidget):
        if name not in self.flyouts:
            self.flyouts[name] = FLYOUTS[name](self)
            self.flyouts[name].installEventFilter(self)
        flyout = self.flyouts[name]
        was_open = flyout.isVisible()
        self.close_flyouts()
        self.hide_hint()
        if not was_open:
            flyout.refresh()
            flyout.adjustSize()
            button = QRect(anchor.mapTo(self, QPoint(0, 0)), anchor.size())
            bar = self.toolbar.geometry()
            flyout.move(popup_position(flyout.size(), QRect(button.x(), bar.y(), button.width(), bar.height()),
                                       self.size()))
            flyout.show()
            flyout.raise_()
        self._ui_changed()

    def close_flyouts(self):
        open_flyouts = [fl for fl in self.flyouts.values() if fl.isVisible()]
        for fl in open_flyouts:
            fl.hide()
        if open_flyouts:
            self._ui_changed()

    def show_hint(self, button: QWidget):
        self._hint_target = button
        if self.hint.isVisible():
            self._show_hint_now()
        else:
            self._hint_timer.start()

    def hide_hint(self):
        self._hint_timer.stop()
        self._hint_target = None
        self.hint.hide()

    def _show_hint_now(self):
        button = self._hint_target
        if button is None or not button.isVisible():
            return
        self.hint.setText(button.hint)
        self.hint.adjustSize()
        self.hint.move(popup_position(self.hint.size(), QRect(button.mapTo(self, QPoint(0, 0)), button.size()),
                                      self.size()))
        self.hint.show()
        self.hint.raise_()

    def show_help(self):
        if self.mode != "draw":
            self.set_mode("draw", toast=False)
        self.help.adjustSize()
        self.help.move((self.width() - self.help.width()) // 2, (self.height() - self.help.height()) // 2)
        self.help.show()
        self.help.raise_()

    def toggle_help(self):
        if self.help.isVisible():
            self.help.hide()
        else:
            self.show_help()

    # ============================================================= belge
    def _finish_pending(self):
        """Sayfa değişmeden önce yarım kalan yazı/çizim/silgiyi tamamlar."""
        self.commit_text()
        self._cancel_live()

    def _page_changed(self, switched: bool = False):
        self.doc.dirty = True
        if switched:  # kaybolan çizgiler önceki sayfaya aitti
            self.fading.clear()
        self._cache = None
        self._ui_changed()
        self.update()

    def _add_item(self, item):
        self.doc.page.add(item)
        self.doc.dirty = True
        if self._cache is not None:
            with render.painting(self._cache) as p:
                render.draw_item(p, item)
        self.update(render.item_bounds(item).toAlignedRect())
        self._ui_changed()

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
        self._ui_changed()
        self.update()
        self.toast("Çizimler gösteriliyor" if self.drawings_visible else "Çizimler gizlendi")

    def _switch_board(self, board: str):
        self._finish_pending()
        self.doc.board = board
        self.doc.dirty = True
        self.fading.clear()
        self._cache = None
        self.update()

    def set_board(self, board: str):
        if board == self.doc.board:
            return
        self._switch_board(board)
        self._board_before_pass = None
        self._fix_color_contrast(board)
        if board != "seffaf" and self.mode != "draw":
            self.set_mode("draw", toast=False)
        self._ui_changed()
        index, count = self.doc.page_info()
        self.toast(BOARD_NAMES[board] + (f" – sayfa {index}/{count}" if count > 1 else ""))

    def _fix_color_contrast(self, board: str):
        """Seçili renk yeni tahtada okunmuyorsa (kara tahtada siyah gibi) değiştirir."""
        lightness = QColor(self.color).lightnessF()
        if board in render.DARK_BOARDS and lightness < 0.3:
            self.set_color("#FFFFFF")
        elif board not in render.DARK_BOARDS and board != "seffaf" and lightness > 0.9:
            self.set_color("#212121")

    def cycle_board(self):
        self.set_board(BOARDS[(BOARDS.index(self.doc.board) + 1) % len(BOARDS)])

    def go_page(self, delta: int):
        self._finish_pending()
        if self.doc.go_page(delta):
            self._page_changed(switched=True)
            self.toast("Sayfa {} / {}".format(*self.doc.page_info()))

    def new_page(self):
        self._finish_pending()
        self.doc.new_page()
        self._page_changed(switched=True)
        self.toast("Yeni sayfa {} / {}".format(*self.doc.page_info()))

    def delete_page(self):
        self._finish_pending()
        if self.doc.delete_page():
            self._page_changed(switched=True)
            self.toast("Sayfa silindi – şimdi {} / {}".format(*self.doc.page_info()))

    def toggle_curtain(self):
        self.curtain_y = None if self.curtain_active else 0.0
        if self.curtain_active and self.mode != "draw":
            self.set_mode("draw", toast=False)
        self._ui_changed()
        self.update()

    def save_session(self):
        try:
            if self.doc.dirty:
                self.doc.save(SESSION_FILE)
        except OSError as e:  # kayıt hatası uygulamayı durdurmasın
            self.log(f"Oturum kaydedilemedi: {e}")
        if not self.settings.save():
            self.log("Ayarlar kaydedilemedi")

    def quit_app(self):
        self.commit_text()
        self.save_session()
        QApplication.quit()

    # ==================================================== ekran görüntüsü
    def screenshot(self):
        self.commit_text()
        self.capture.screenshot()

    def export_png(self):
        self.capture.export_png()

    def set_capture_hidden(self, hidden: bool):
        """Ekran görüntüsü sırasında arayüzü gizler ve sonra aynen geri getirir."""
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

    def render_image(self) -> QImage:
        """Tahta ve çizimler (arayüz olmadan) – yedek ekran görüntüsü ve PNG için."""
        dpr = self.devicePixelRatioF()
        img = QImage(int(self.width() * dpr), int(self.height() * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        with render.painting(img) as p:
            render.draw_board(p, self.doc.board, QRectF(self.rect()))
            for item in self.doc.page.items:
                render.draw_item(p, item)
        return img

    # ================================================================ çizim
    def _drawings_cache(self) -> QPixmap:
        if self._cache is None:
            dpr = self.devicePixelRatioF()
            pm = QPixmap(max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            with render.painting(pm) as p:
                for item in self.doc.page.items:
                    render.draw_item(p, item)
            self._cache = pm
        return self._cache

    def resizeEvent(self, e):
        self._cache = None
        self._place_panels()
        if self.help.isVisible():
            self.show_help()
        super().resizeEvent(e)

    def paintEvent(self, ev):
        """Katmanlar alttan üste: tahta, çizimler, sürmekte olan çizim, lazer/spot, perde, çerçeve, bildirim."""
        now = time.monotonic()
        full = QRectF(self.rect())
        with render.painting(self) as p:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillRect(ev.rect(), Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            render.draw_board(p, self.doc.board, full, QRectF(ev.rect()))
            if self.drawings_shown():
                self._paint_drawings(p, now)
            self._paint_in_progress(p)
            if self.mode == "draw":
                self._paint_pointer_tools(p, full, now)
                if self.curtain_active:  # fare modunda perde ekranı kapatmasın
                    overlays.paint_curtain(p, full, self.curtain_y)
                if self.doc.board == "seffaf" and not self.capture_hidden:
                    self._paint_draw_frame(p, full)
            self.toasts.paint(p, now)

    def _paint_drawings(self, p: QPainter, now: float):
        p.drawPixmap(QPointF(0, 0), self._drawings_cache())
        for fading in self.fading:
            render.draw_item(p, fading.item, fade_opacity(now - fading.released, self.fade_secs))

    def _paint_in_progress(self, p: QPainter):
        if self._live is not None:
            kind = "highlighter" if self._live_tool == "highlighter" else "pen"
            render.draw_points(p, self._live, self.color, self.width_value(self._live_tool), kind)
        preview = self._preview_shape()
        if preview is not None:
            render.draw_item(p, preview)
        if self._erasing and self._cursor_pos is not None and self.tool != "eraser":  # sağ tık silgisi
            r = self._eraser_radius()
            p.setPen(QPen(QColor(255, 255, 255, 200), 1.5, Qt.PenStyle.DashLine))
            p.setBrush(QColor(255, 255, 255, 30))
            p.drawEllipse(self._cursor_pos, r, r)

    def _paint_pointer_tools(self, p: QPainter, full: QRectF, now: float):
        self.trail.paint(p, now)
        if self._cursor_pos is None:
            return
        if self.tool == "laser":
            overlays.paint_laser_dot(p, self._cursor_pos)
        elif self.tool == "spot":
            overlays.paint_spot(p, full, self._cursor_pos, self.settings["spot_radius"])

    @staticmethod
    def _paint_draw_frame(p: QPainter, full: QRectF):
        p.setPen(QPen(QColor(*theme.ACCENT_RGB, 150), DRAW_FRAME_WIDTH))
        p.setBrush(Qt.BrushStyle.NoBrush)
        half = DRAW_FRAME_WIDTH / 2
        p.drawRect(full.adjusted(half, half, -half, -half))

    # ------------------------------------------------------------- bildirim
    def toast(self, text: str, at: QPointF | None = None, life: float = overlays.TOAST_LIFE):
        toast = self.toasts.show(text, time.monotonic(), self.width(), at, life)
        self.update(toast.dirty_rect().toAlignedRect())
        self._ensure_anim()

    # ------------------------------------------------------------ animasyon
    def _ensure_anim(self):
        if not self._anim.isActive():
            self._anim.start()

    def _tick(self):
        now = time.monotonic()
        dirty = QRegion()
        for fading in self.fading:
            if now - fading.released >= self.fade_secs:  # sönmeye başladı
                dirty = dirty.united(QRegion(render.item_bounds(fading.item).toAlignedRect()))
        self.fading = [f for f in self.fading if now - f.released < self.fade_secs + FADE_OUT]
        if self.trail:
            dirty = dirty.united(QRegion(self.trail.bounds().toAlignedRect()))
            self.trail.prune(now)
        for rect in self.toasts.prune(now):
            dirty = dirty.united(QRegion(rect.toAlignedRect()))
        if not dirty.isEmpty():
            self.update(dirty)
        if not (self.fading or self.trail or self._laser_down or self.toasts):
            self._anim.stop()

    # ================================================================= fare
    def _close_overlays(self) -> bool:
        """Açık panel/yardım varsa kapatır; tıklama başka bir şey yapmasın diye True döner."""
        was_open = self.help.isVisible() or any(fl.isVisible() for fl in self.flyouts.values())
        self.help.hide()
        self.close_flyouts()
        return was_open

    def mousePressEvent(self, e):
        if self.mode != "draw":
            return
        pos = e.position()
        self._cursor_pos = pos
        self.hide_hint()
        if self._close_overlays():
            return
        if self.text_edit:
            self.commit_text()
            return
        if self.curtain_active and overlays.curtain_handle(self.curtain_y, self.width()).contains(pos):
            self._curtain_drag = pos.y() - self.curtain_y
        elif e.button() == Qt.MouseButton.RightButton:
            self._begin_erase(pos)
        elif e.button() == Qt.MouseButton.LeftButton:
            self._press_tool(pos)

    def _press_tool(self, pos: QPointF):
        t = self.tool
        if t in tools.FREEHAND:
            self._live = [(pos.x(), pos.y())]
            self._live_tool = t
            self._last_move = time.monotonic()
            self.update(render.points_bounds(self._live, self.width_value(t)).toAlignedRect())
        elif t in tools.SHAPE_TOOLS:
            self._shape_start = self._shape_end = pos
        elif t == "eraser":
            self._begin_erase(pos)
        elif t == "text":
            self._start_text(pos)
        elif t == "laser":
            self._laser_down = True
            self.trail.add(pos.x(), pos.y(), time.monotonic())
            self._ensure_anim()

    def mouseMoveEvent(self, e):
        pos = e.position()
        old, self._cursor_pos = self._cursor_pos, pos
        if self.mode != "draw":
            return
        if self._curtain_drag is not None:
            self._drag_curtain(pos)
        elif self._live is not None:
            self._extend_stroke(pos)
        elif self._shape_start is not None:
            before = self._preview_bounds()
            self._shape_end = pos
            self.update(QRegion(before).united(QRegion(self._preview_bounds())))
        elif self._erasing:
            self._erase_to(pos)
        elif self.tool == "laser":
            if self._laser_down:
                self.trail.add(pos.x(), pos.y(), time.monotonic())
                self._ensure_anim()
            self._update_around(old, pos, overlays.laser_dot_rect)
        elif self.tool == "spot":
            if old is None:
                self.update()
            radius = self.settings["spot_radius"]
            self._update_around(old, pos, lambda q: overlays.spot_rect(q, radius))

    def _update_around(self, old: QPointF | None, new: QPointF, rect_of):
        for q in (old, new):
            if q is not None:
                self.update(rect_of(q).toAlignedRect())

    def _drag_curtain(self, pos: QPointF):
        prev = self.curtain_y
        self.curtain_y = max(0.0, min(self.height() - CURTAIN_MIN_VISIBLE, pos.y() - self._curtain_drag))
        top = min(prev, self.curtain_y)
        self.update(QRect(0, int(top) - 2, self.width(),
                          int(abs(prev - self.curtain_y)) + overlays.CURTAIN_HANDLE_H * 2))

    def _extend_stroke(self, pos: QPointF):
        lx, ly = self._live[-1]
        if math.hypot(pos.x() - lx, pos.y() - ly) >= MIN_STROKE_STEP:
            self._live.append((pos.x(), pos.y()))
            self._last_move = time.monotonic()
            # yumuşatma son birkaç noktayı etkiler
            self.update(render.points_bounds(self._live[-4:], self.width_value(self._live_tool)).toAlignedRect())

    def mouseReleaseEvent(self, e):
        left = e.button() == Qt.MouseButton.LeftButton
        if self._curtain_drag is not None:
            self._curtain_drag = None
        elif self._live is not None and left:
            self._finish_freehand()
        elif self._shape_start is not None and left:
            self._finish_shape()
        elif self._erasing:
            self._end_erase()
        self._laser_down = False

    def leaveEvent(self, e):
        if self.tool in ("laser", "spot") and self._cursor_pos is not None:
            self._cursor_pos = None
            self.update()

    def wheelEvent(self, e):
        if self.mode != "draw":
            return
        step = 1 if e.angleDelta().y() > 0 else -1
        if self.tool == "spot":
            self.settings.set("spot_radius", self.settings["spot_radius"] + step * SPOT_STEP)
            self.update()
        else:
            self._nudge_width(step)

    def _cancel_live(self):
        self._live = None
        self._shape_start = self._shape_end = None
        if self._erasing:
            self._end_erase()
        self._curtain_drag = None
        self._laser_down = False

    # ---------------------------------------------------------- serbest çizim
    def _finish_freehand(self):
        pts, tool = self._live, self._live_tool
        self._live = None
        now = time.monotonic()
        width = self.width_value(tool)
        self.update(render.points_bounds(pts, width).toAlignedRect())
        held_still = tool == "pen" and len(pts) > 8 and now - self._last_move > HOLD_TO_SHAPE
        if tool == "smart" or held_still:
            shape = recognize(pts)
            if shape:
                item = Shape(shape["kind"], tuple(tuple(p) for p in shape["points"]), self.color, width, False)
                self._add_item(item)
                bounds = render.item_bounds(item)
                self.toast(shape["label"], at=QPointF(bounds.center().x(), bounds.top() - 6), life=SHAPE_LABEL_LIFE)
                return
        stroke = Stroke("highlighter" if tool == "highlighter" else "pen", tuple(pts), self.color, width)
        if tool == "fade":
            self.fading.append(FadingStroke(stroke, now))
            self._ensure_anim()
        else:
            self._add_item(stroke)

    # ----------------------------------------------------------------- şekil
    def _preview_shape(self) -> Shape | None:
        a, b = self._shape_start, self._shape_end
        if a is None or b is None or math.hypot(b.x() - a.x(), b.y() - a.y()) < MIN_SHAPE_DRAG:
            return None
        shift = bool(QGuiApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        kind, points = geometry.shape_points(self.tool, (a.x(), a.y()), (b.x(), b.y()), shift)
        return Shape(kind, points, self.color, self.width_value(), self.fill)

    def _preview_bounds(self) -> QRect:
        shape = self._preview_shape()
        if shape is None:
            p = (self._shape_start or QPointF()).toPoint()
            return QRect(p.x() - PREVIEW_PAD, p.y() - PREVIEW_PAD, 2 * PREVIEW_PAD, 2 * PREVIEW_PAD)
        pad = PREVIEW_PAD // 2
        return render.item_bounds(shape).toAlignedRect().adjusted(-pad, -pad, pad, pad)

    def _finish_shape(self):
        item = self._preview_shape()
        self.update(self._preview_bounds())
        self._shape_start = self._shape_end = None
        if item is not None:
            self._add_item(item)

    # ----------------------------------------------------------------- silgi
    def _eraser_radius(self) -> float:
        return float(self.settings["widths"]["eraser"]) / 2

    def _begin_erase(self, pos: QPointF):
        self._erasing = True
        self._erase_page = self.doc.page
        self._erase_page.begin_edit()
        self._erase_last = pos
        self._erase_at(pos)

    def _erase_to(self, pos: QPointF):
        start = self._erase_last or pos
        r = self._eraser_radius()
        step = max(ERASE_MIN_STEP, r * ERASE_STEP)  # hızlı harekette aradaki çizgiler atlanmasın
        steps = max(1, int(math.hypot(pos.x() - start.x(), pos.y() - start.y()) / step))
        for i in range(1, steps + 1):
            t = i / steps
            self._erase_at(QPointF(start.x() + (pos.x() - start.x()) * t, start.y() + (pos.y() - start.y()) * t))
        self._erase_last = pos
        if self.tool != "eraser":  # sağ tık silgisinin halkasını yeniden çiz
            m = r + PREVIEW_PAD
            self.update(QRectF(start.x() - m, start.y() - m, 2 * m, 2 * m).toAlignedRect()
                        .united(QRectF(pos.x() - m, pos.y() - m, 2 * m, 2 * m).toAlignedRect()))

    def _erase_at(self, pos: QPointF):
        r = self._eraser_radius()
        x, y = pos.x(), pos.y()
        hit_area = QRectF(x - r, y - r, 2 * r, 2 * r)
        partial = self.eraser_mode == "parca"
        kept, changed = [], False
        for item in self._erase_page.items:
            if not render.item_bounds(item).intersects(hit_area):
                kept.append(item)
            elif partial and isinstance(item, Stroke):
                parts = render.erase_stroke(item, x, y, r)
                kept.extend([item] if parts is None else parts)
                changed |= parts is not None
            elif render.item_hit(item, x, y, r):
                changed = True
            else:
                kept.append(item)
        fading_before = len(self.fading)  # kaybolan çizgiler de silinebilir
        self.fading = [f for f in self.fading if not render.item_hit(f.item, x, y, r)]
        if changed:
            self._erase_page.replace_items(kept)
            self._page_changed()
        elif len(self.fading) != fading_before:
            self.update()

    def _end_erase(self):
        self._erasing = False
        self._erase_last = None
        if self._erase_page is not None:
            self._erase_page.end_edit()
            self._erase_page = None
        self._ui_changed()
        self.update()

    # ----------------------------------------------------------------- yazı
    def _start_text(self, pos: QPointF):
        size = self.width_value("text")
        editor = TextEditor(self, self.color, size)
        ascent = QFontMetricsF(render.text_font(size)).ascent()
        offset = TextEditor.PAD + 2
        editor.move(int(pos.x() - offset), int(pos.y() - ascent * 0.7 - offset))  # tık ≈ ilk satırın ortası
        editor.show()
        editor.setFocus()
        self.text_edit = editor

    def commit_text(self):
        editor = self._close_text_editor()
        if editor is not None and editor.toPlainText().strip():
            origin = editor.text_origin()
            self._add_item(Text((origin.x(), origin.y()), editor.toPlainText().rstrip(), editor.color,
                                editor.size_px))

    def cancel_text(self):
        self._close_text_editor()

    def _close_text_editor(self) -> TextEditor | None:
        editor, self.text_edit = self.text_edit, None
        if editor is not None:
            editor.hide()
            editor.deleteLater()
            self.setFocus()
        return editor

    # =============================================================== klavye
    def keyPressEvent(self, e):
        """Öncelik: Esc → Ctrl kısayolları → araç harfleri → rakamlar → diğer tuşlar."""
        if self.mode != "draw":
            return
        k = e.key()
        mods = e.modifiers()
        if k == _key(K.Key_Escape):
            self._on_escape()
        elif k == _key(K.Key_Shift):
            self._refresh_shape_preview()
        elif mods & Qt.KeyboardModifier.ControlModifier:
            if k == _key(K.Key_Z) and mods & Qt.KeyboardModifier.ShiftModifier:
                self.redo()
            elif k in self._ctrl_keys:
                self._ctrl_keys[k]()
            # tanımsız Ctrl+tuş bilerek hiçbir şey yapmaz (Ctrl+S akıllı kalemi seçmesin)
        elif k in tools.TOOL_KEY_CODES:
            self.select_tool(tools.TOOL_KEY_CODES[k], from_toolbar=False)
        elif _key(K.Key_1) <= k <= _key(K.Key_9):
            self.set_color(PALETTE[k - _key(K.Key_1)])
        elif k in self._plain_keys:
            self._plain_keys[k]()

    def keyReleaseEvent(self, e):
        if e.key() == _key(K.Key_Shift):
            self._refresh_shape_preview()

    def _refresh_shape_preview(self):
        if self._shape_start is not None:
            self.update()

    def _on_escape(self):
        if self._close_overlays():
            return
        if self._live is not None or self._shape_start is not None:
            self._cancel_live()
            self.update()
            return
        self.set_mode("pass")

    # ================================================================== IPC
    def handle_command(self, command: str):
        action = self._commands.get(command.strip())
        if action is not None:
            action()
