"""Abdi Kalem – araç çubuğu, açılır paneller, balon, yardım."""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget)

from . import icons, render
from .model import BOARD_NAMES, BOARDS
from .settings import PALETTE, WIDTH_RANGES

ACCENT = "#5B8CFF"
ACCENT2 = "#8B5CF6"

STYLE = f"""
QFrame#panel {{ background: rgba(23,25,33,244); border: 1px solid rgba(255,255,255,22); border-radius: 18px; }}
QToolButton {{ border: none; border-radius: 11px; background: transparent; color: #D7DBE4; }}
QToolButton:hover {{ background: rgba(255,255,255,22); }}
QToolButton:checked {{ background: {ACCENT}; }}
QToolButton:checked:hover {{ background: #739DFF; }}
QLabel {{ color: #C9CED8; font-size: 12px; background: transparent; }}
QLabel#title {{ color: #8A91A0; font-size: 10.5px; font-weight: 700; letter-spacing: 1px; }}
QLabel#value {{ color: #FFFFFF; font-size: 12px; font-weight: 600; }}
QLabel#hint {{ background: rgba(12,14,19,238); color: #F2F4F8; padding: 5px 10px; border-radius: 8px;
              font-size: 12px; border: 1px solid rgba(255,255,255,18); }}
QLabel#note {{ color: #8A91A0; font-size: 11px; }}
QSlider {{ min-height: 20px; }}
QSlider::groove:horizontal {{ height: 6px; background: rgba(255,255,255,30); border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #FFFFFF; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }}
QSlider#hue::groove:horizontal {{ height: 10px; border-radius: 5px;
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF0000, stop:0.17 #FFFF00, stop:0.33 #00FF00,
              stop:0.5 #00FFFF, stop:0.67 #0000FF, stop:0.83 #FF00FF, stop:1 #FF0000); }}
QSlider#hue::sub-page:horizontal {{ background: transparent; }}
QSlider#hue::handle:horizontal {{ margin: -4px 0; border: 2px solid rgba(0,0,0,90); }}
QPushButton#row {{ text-align: left; padding: 8px 12px; border: none; border-radius: 10px; color: #DDE1EA;
                  background: transparent; font-size: 13px; }}
QPushButton#row:hover {{ background: rgba(255,255,255,20); }}
QPushButton#row:checked {{ background: rgba(91,140,255,60); color: #FFFFFF; }}
QPushButton#danger {{ text-align: left; padding: 8px 12px; border: none; border-radius: 10px; color: #FF8A80;
                     background: transparent; font-size: 13px; }}
QPushButton#danger:hover {{ background: rgba(255,82,82,40); }}
QPushButton#seg {{ padding: 7px 12px; border-radius: 9px; background: rgba(255,255,255,16); color: #DDE1EA;
                  border: none; font-size: 12px; }}
QPushButton#seg:checked {{ background: {ACCENT}; color: white; }}
QFrame#help {{ background: rgba(20,22,29,248); border: 1px solid rgba(255,255,255,26); border-radius: 22px; }}
"""


def shadow(w: QWidget, blur=30, dy=8, alpha=120):
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    eff.setColor(QColor(0, 0, 0, alpha))
    w.setGraphicsEffect(eff)


def separator(parent, vertical=True) -> QFrame:
    s = QFrame(parent)
    if vertical:
        s.setFixedSize(1, 26)
    else:
        s.setFixedHeight(1)
    s.setStyleSheet("background: rgba(255,255,255,26);")
    return s


def title(text, parent) -> QLabel:
    lb = QLabel(text.upper(), parent)
    lb.setObjectName("title")
    return lb


# ---------------------------------------------------------------- düğmeler
class HintMixin:
    hint = ""

    def enterEvent(self, e):
        c = self.window()
        if hasattr(c, "show_hint") and self.hint:
            c.show_hint(self)
        super().enterEvent(e)

    def leaveEvent(self, e):
        c = self.window()
        if hasattr(c, "hide_hint"):
            c.hide_hint()
        super().leaveEvent(e)


class IconButton(HintMixin, QToolButton):
    def __init__(self, icon_name, hint, parent, checkable=False, size=40):
        super().__init__(parent)
        self.hint = hint
        self.setFixedSize(size, size)
        self.setIconSize(QSize(22, 22))
        self.setCheckable(checkable)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_icon(icon_name)

    def set_icon(self, name):
        self.icon_name = name
        self.setIcon(icons.icon(name))


class ModeSwitch(QWidget):
    """[ ✏ Çiz | 🖱 Fare ] segmentli anahtar."""

    W, H = 128, 40

    def __init__(self, parent, canvas):
        super().__init__(parent)
        self.c = canvas
        self.setFixedSize(self.W, self.H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.draw_mode = False
        self.hover = None
        self.setMouseTracking(True)
        self._pm = {
            ("pen", True): icons.pixmap("pen", "#FFFFFF", 18),
            ("pen", False): icons.pixmap("pen", "#AEB4C0", 18),
            ("pointer", True): icons.pixmap("pointer", "#FFFFFF", 18),
            ("pointer", False): icons.pixmap("pointer", "#AEB4C0", 18),
        }

    def set_draw(self, on: bool):
        self.draw_mode = on
        self.update()

    def mouseMoveEvent(self, e):
        h = 0 if e.position().x() < self.W / 2 else 1
        if h != self.hover:
            self.hover = h
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.c.set_mode("draw" if e.position().x() < self.W / 2 else "pass")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0.5, 0.5, self.W - 1, self.H - 1)
        bg = QPainterPath()
        bg.addRoundedRect(r, 12, 12)
        p.fillPath(bg, QColor(255, 255, 255, 14))
        half = (self.W - 6) / 2
        active = 0 if self.draw_mode else 1
        ar = QRectF(3 + active * half, 3, half, self.H - 6)
        ap = QPainterPath()
        ap.addRoundedRect(ar, 9, 9)
        if self.draw_mode:
            g = QLinearGradient(ar.topLeft(), ar.bottomRight())
            g.setColorAt(0, QColor(ACCENT))
            g.setColorAt(1, QColor(ACCENT2))
            p.fillPath(ap, g)
        else:
            p.fillPath(ap, QColor("#3A3F4E"))
        if self.hover is not None and self.hover != active:
            hp = QPainterPath()
            hp.addRoundedRect(QRectF(3 + self.hover * half, 3, half, self.H - 6), 9, 9)
            p.fillPath(hp, QColor(255, 255, 255, 18))
        f = p.font()
        f.setPixelSize(13)
        f.setWeight(f.Weight.DemiBold)
        p.setFont(f)
        for i, (ic, label) in enumerate((("pen", "Çiz"), ("pointer", "Fare"))):
            on = i == active
            x0 = 3 + i * half
            fm = p.fontMetrics()
            tw = 18 + 6 + fm.horizontalAdvance(label)
            x = x0 + (half - tw) / 2
            p.drawPixmap(QPointF(x, (self.H - 18) / 2), self._pm[(ic, on)])
            p.setPen(QColor("#FFFFFF") if on else QColor("#AEB4C0"))
            p.drawText(QRectF(x + 24, 0, tw, self.H), Qt.AlignmentFlag.AlignVCenter, label)


class ColorButton(HintMixin, QToolButton):
    def __init__(self, parent, canvas):
        super().__init__(parent)
        self.c = canvas
        self.hint = "Renk ve kalınlık"
        self.setFixedSize(40, 40)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor(self.c.color)
        ctr = QPointF(20, 20)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(ctr, 14, 14)
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.setBrush(col)
        w = self.c.width_value()
        rad = 11 if w is None else max(4.0, min(11.0, 3 + w / 3))
        p.drawEllipse(ctr, rad, rad)


class Grip(QWidget):
    """Araç çubuğunu sürükleme tutamağı."""

    def __init__(self, parent, canvas, target):
        super().__init__(parent)
        self.c = canvas
        self.target = target
        self.setFixedSize(16, 40)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self._off = None
        self._pm = icons.pixmap("grip", "#6B7280", 18)

    def paintEvent(self, e):
        QPainter(self).drawPixmap(QPointF(-1, 11), self._pm)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.c.close_flyouts()
            self._off = self.target.pos() - e.scenePosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._off is not None:
            self.c.move_panel(self.target, e.scenePosition().toPoint() + self._off)

    def mouseReleaseEvent(self, e):
        if self._off is not None:
            self._off = None
            self.c.panel_moved(self.target)

    def mouseDoubleClickEvent(self, e):
        self.c.center_toolbar()


# --------------------------------------------------------------- araç çubuğu
FREEHAND_TOOLS = [
    ("pen", "pen", "Kalem  (P)"),
    ("highlighter", "highlighter", "Fosforlu kalem  (H)"),
    ("smart", "smart", "Akıllı kalem – kare, daire, üçgen çizin, kendisi düzeltir  (S)"),
    ("fade", "fade", "Kaybolan kalem – birkaç saniye sonra silinir  (F)"),
    ("laser", "laser", "Lazer işaretçi  (L)"),
]
SHAPE_TOOLS = ("line", "arrow", "rect", "ellipse", "triangle")
SHAPE_NAMES = {"line": "Çizgi  (Ç)", "arrow": "Ok  (A)", "rect": "Dikdörtgen  (R)",
               "ellipse": "Elips / daire  (O)", "triangle": "Üçgen  (Ü)"}


class Toolbar(QFrame):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.c = canvas
        self.setObjectName("panel")
        self.setCursor(Qt.CursorShape.ArrowCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 7, 10, 7)
        lay.setSpacing(3)

        lay.addWidget(Grip(self, canvas, self))
        self.mode = ModeSwitch(self, canvas)
        lay.addWidget(self.mode)
        lay.addSpacing(4)
        lay.addWidget(separator(self))

        self.tool_btns: dict[str, IconButton] = {}
        for tool, ic, hint in FREEHAND_TOOLS:
            b = IconButton(ic, hint, self, checkable=True)
            b.clicked.connect(lambda _=False, t=tool: self.c.select_tool(t))
            self.tool_btns[tool] = b
            lay.addWidget(b)
        lay.addWidget(separator(self))

        self.shapes = IconButton("shapes", "Şekiller", self, checkable=True)
        self.shapes.clicked.connect(lambda: self.c.toggle_flyout("shapes", self.shapes))
        lay.addWidget(self.shapes)
        for tool, ic, hint in (("text", "text", "Yazı  (T)"), ("eraser", "eraser", "Silgi  (E) – sağ tık da siler")):
            b = IconButton(ic, hint, self, checkable=True)
            b.clicked.connect(lambda _=False, t=tool: self.c.select_tool(t))
            self.tool_btns[tool] = b
            lay.addWidget(b)
        lay.addWidget(separator(self))

        self.color = ColorButton(self, canvas)
        self.color.clicked.connect(lambda: self.c.toggle_flyout("style", self.color))
        lay.addWidget(self.color)
        lay.addWidget(separator(self))

        self.undo = IconButton("undo", "Geri al  (Ctrl+Z)", self)
        self.undo.clicked.connect(self.c.undo)
        self.redo = IconButton("redo", "İleri al  (Ctrl+Y)", self)
        self.redo.clicked.connect(self.c.redo)
        self.trash = IconButton("trash", "Sayfayı temizle  (Delete)", self)
        self.trash.clicked.connect(self.c.clear_page)
        for b in (self.undo, self.redo, self.trash):
            lay.addWidget(b)
        lay.addWidget(separator(self))

        self.board = IconButton("board", "Tahta ve sayfalar", self, checkable=True)
        self.board.clicked.connect(lambda: self.c.toggle_flyout("board", self.board))
        self.present = IconButton("present", "Sunum: spot ışığı ve perde", self, checkable=True)
        self.present.clicked.connect(lambda: self.c.toggle_flyout("present", self.present))
        self.eye = IconButton("eye", "Çizimleri gizle / göster  (G)", self)
        self.eye.clicked.connect(self.c.toggle_visible)
        for b in (self.board, self.present, self.eye):
            lay.addWidget(b)
        lay.addWidget(separator(self))

        self.camera = IconButton("camera", "Ekran görüntüsü al  (Ctrl+S)", self)
        self.camera.clicked.connect(self.c.screenshot)
        self.more = IconButton("more", "Diğer", self, checkable=True)
        self.more.clicked.connect(lambda: self.c.toggle_flyout("more", self.more))
        self.collapse = IconButton("collapse", "Küçült", self)
        self.collapse.clicked.connect(self.c.collapse)
        for b in (self.camera, self.more, self.collapse):
            lay.addWidget(b)
        shadow(self)

    def sync(self):
        c = self.c
        t = c.tool
        self.mode.set_draw(c.mode == "draw")
        for tool, b in self.tool_btns.items():
            b.setChecked(t == tool)
        in_shape = t in SHAPE_TOOLS
        self.shapes.setChecked(in_shape or c.is_flyout_open("shapes"))
        self.shapes.set_icon(t if in_shape else "shapes")
        self.color.update()
        page = c.doc.page
        self.undo.setEnabled(bool(page.undo))
        self.redo.setEnabled(bool(page.redo))
        self.trash.setEnabled(bool(page.items))
        self.eye.set_icon("eye" if c.drawings_visible else "eye_off")
        self.board.setChecked(c.doc.board != "seffaf" or c.is_flyout_open("board"))
        self.present.setChecked(t == "spot" or c.curtain_y is not None or c.is_flyout_open("present"))
        self.more.setChecked(c.is_flyout_open("more"))


# --------------------------------------------------------------- paneller
class Flyout(QFrame):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.c = canvas
        self.setObjectName("panel")
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 12, 14, 14)
        self.lay.setSpacing(8)
        shadow(self, 28, 6, 110)
        self.hide()

    def refresh(self):
        pass


class Swatch(QToolButton):
    def __init__(self, color, parent, size=26):
        super().__init__(parent)
        self.col = color
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.selected = False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        ctr = QPointF(s / 2, s / 2)
        if self.selected:
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(ctr, s / 2 - 1.5, s / 2 - 1.5)
        p.setPen(QPen(QColor(255, 255, 255, 50), 1))
        p.setBrush(QColor(self.col))
        rad = s / 2 - (5 if self.selected else 3)
        if self.underMouse() and not self.selected:
            rad += 1
        p.drawEllipse(ctr, rad, rad)


class StrokePreview(QWidget):
    def __init__(self, parent, canvas):
        super().__init__(parent)
        self.c = canvas
        self.setFixedHeight(46)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg = QPainterPath()
        bg.addRoundedRect(r, 10, 10)
        dark = self.c.doc.board in render.DARK_BOARDS or QColor(self.c.color).lightnessF() > 0.75
        p.fillPath(bg, QColor("#2A2E3A") if dark else QColor("#ECEEF2"))
        p.setClipPath(bg)
        t = self.c.tool
        w = self.c.width_value() or 4
        if t == "eraser":
            p.setPen(QPen(QColor("#8A91A0"), 1.5, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            d = min(w, 40)
            p.drawEllipse(QPointF(r.center()), d / 2, d / 2)
            return
        if t == "text":
            f = render.text_font(min(w, 34))
            p.setFont(f)
            p.setPen(QColor(self.c.color))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Abdi Kalem")
            return
        pts = [(18 + i * (r.width() - 36) / 40, r.center().y() + math.sin(i / 40 * math.pi * 2) * 9)
               for i in range(41)]
        kind = "highlighter" if t == "highlighter" else "pen"
        render.draw_points(p, pts, self.c.color, min(w, 30), kind)


class StyleFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.setFixedWidth(300)
        self.lay.addWidget(title("Renk", self))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.swatches = []
        for i, col in enumerate(PALETTE):
            sw = Swatch(col, self, 28)
            sw.clicked.connect(lambda _=False, c=col: self._pick(c))
            grid.addWidget(sw, i // 8, i % 8)
            self.swatches.append(sw)
        self.lay.addLayout(grid)
        self.hue = QSlider(Qt.Orientation.Horizontal, self)
        self.hue.setObjectName("hue")
        self.hue.setRange(0, 359)
        self.hue.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hue.valueChanged.connect(self._hue)
        self.lay.addWidget(self.hue)

        self.w_title_row = QHBoxLayout()
        self.w_title = title("Kalınlık", self)
        self.w_value = QLabel(self)
        self.w_value.setObjectName("value")
        self.w_title_row.addWidget(self.w_title)
        self.w_title_row.addStretch(1)
        self.w_title_row.addWidget(self.w_value)
        self.w_box = QWidget(self)
        wl = QVBoxLayout(self.w_box)
        wl.setContentsMargins(0, 6, 0, 0)
        wl.setSpacing(8)
        wl.addLayout(self.w_title_row)
        self.width_slider = QSlider(Qt.Orientation.Horizontal, self.w_box)
        self.width_slider.valueChanged.connect(self._width)
        wl.addWidget(self.width_slider)
        self.preview = StrokePreview(self.w_box, canvas)
        wl.addWidget(self.preview)
        self.lay.addWidget(self.w_box)

        # kaybolma süresi
        self.fade_box = QWidget(self)
        fl = QVBoxLayout(self.fade_box)
        fl.setContentsMargins(0, 4, 0, 0)
        fl.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(title("Kaybolma süresi", self.fade_box))
        row.addStretch(1)
        self.fade_value = QLabel(self.fade_box)
        self.fade_value.setObjectName("value")
        row.addWidget(self.fade_value)
        fl.addLayout(row)
        self.fade_slider = QSlider(Qt.Orientation.Horizontal, self.fade_box)
        self.fade_slider.setRange(1, 15)
        self.fade_slider.valueChanged.connect(self._fade)
        fl.addWidget(self.fade_slider)
        self.lay.addWidget(self.fade_box)

        # silgi türü
        self.er_box = QWidget(self)
        el = QHBoxLayout(self.er_box)
        el.setContentsMargins(0, 4, 0, 0)
        el.setSpacing(6)
        self.er_btns = {}
        for key, label in (("parca", "Parça silgi"), ("nesne", "Nesne silgisi")):
            b = QPushButton(label, self.er_box)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._eraser(k))
            el.addWidget(b)
            self.er_btns[key] = b
        self.lay.addWidget(self.er_box)

        self.note = QLabel(self)
        self.note.setObjectName("note")
        self.note.setWordWrap(True)
        self.lay.addWidget(self.note)
        self._busy = False

    def refresh(self):
        self._busy = True
        c = self.c
        cur = QColor(c.color)
        for sw in self.swatches:
            sw.selected = QColor(sw.col) == cur
            sw.update()
        if cur.hsvHue() >= 0:
            self.hue.setValue(cur.hsvHue())
        key = c.width_key()
        self.w_box.setVisible(key is not None)
        if key:
            lo, hi = WIDTH_RANGES[key]
            self.width_slider.setRange(lo, hi)
            self.width_slider.setValue(int(round(c.s["widths"][key])))
            self.w_title.setText(("Yazı boyutu" if key == "text" else
                                  "Silgi boyutu" if key == "eraser" else "Kalınlık").upper())
            self.w_value.setText(f"{int(round(c.s['widths'][key]))} px")
        self.fade_box.setVisible(c.tool == "fade")
        self.fade_slider.setValue(int(c.s["fade_secs"]))
        self.fade_value.setText(f"{int(c.s['fade_secs'])} sn")
        self.er_box.setVisible(c.tool == "eraser")
        for k, b in self.er_btns.items():
            b.setChecked(c.s["eraser_mode"] == k)
        notes = {
            "laser": "Lazer işaretçi kırmızı iz bırakır, iz kendiliğinden söner.",
            "spot": "Spot ışığı: fare tekerleği ile dairenin boyutunu değiştirin.",
            "smart": "Kabaca kare, daire, üçgen ya da çizgi çizin; kalem düzgün şekle çevirir.",
            "pen": "İpucu: çizginin sonunda yarım saniye bekleyip bırakırsanız şekle dönüşür.",
        }
        self.note.setText(notes.get(c.tool, ""))
        self.note.setVisible(c.tool in notes)
        self.preview.update()
        self._busy = False
        self.adjustSize()

    def _pick(self, col):
        self.c.set_color(col)
        self.refresh()

    def _hue(self, v):
        if not self._busy:
            self.c.set_color(QColor.fromHsv(v, 220, 245).name())
            self._busy = True
            for sw in self.swatches:
                sw.selected = False
                sw.update()
            self.preview.update()
            self._busy = False

    def _width(self, v):
        if not self._busy:
            self.c.set_width(v)
            self.w_value.setText(f"{v} px")
            self.preview.update()

    def _fade(self, v):
        if not self._busy:
            self.c.s["fade_secs"] = v
            self.fade_value.setText(f"{v} sn")

    def _eraser(self, k):
        self.c.s["eraser_mode"] = k
        self.refresh()


class ShapesFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.lay.addWidget(title("Şekiller", self))
        row = QHBoxLayout()
        row.setSpacing(4)
        self.btns = {}
        for t in SHAPE_TOOLS:
            b = IconButton(t, SHAPE_NAMES[t], self, checkable=True, size=44)
            b.clicked.connect(lambda _=False, tt=t: self._pick(tt))
            row.addWidget(b)
            self.btns[t] = b
        row.addSpacing(4)
        row.addWidget(separator(self))
        row.addSpacing(4)
        self.fill = IconButton("fill", "Dolgulu şekil", self, checkable=True, size=44)
        self.fill.clicked.connect(self._fill)
        row.addWidget(self.fill)
        self.lay.addLayout(row)
        note = QLabel("Shift basılıyken: kare, daire, 45° çizgi", self)
        note.setObjectName("note")
        self.lay.addWidget(note)

    def refresh(self):
        for t, b in self.btns.items():
            b.setChecked(self.c.tool == t)
        self.fill.setChecked(bool(self.c.s["fill"]))

    def _pick(self, t):
        self.c.select_tool(t, from_toolbar=False)
        self.c.close_flyouts()

    def _fill(self):
        self.c.s["fill"] = self.fill.isChecked()


class BoardTile(HintMixin, QToolButton):
    def __init__(self, board, parent):
        super().__init__(parent)
        self.b = board
        self.setFixedSize(86, 72)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(9, 7, 68, 40)
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        p.setClipPath(path)
        if self.b == "seffaf":
            for i in range(0, 68, 8):
                for j in range(0, 40, 8):
                    p.fillRect(QRectF(r.x() + i, r.y() + j, 8, 8),
                               QColor("#3A3F4C") if (i + j) // 8 % 2 else QColor("#2C303B"))
        else:
            p.translate(r.topLeft())
            p.scale(0.2, 0.2)
            render.draw_board(p, self.b, QRectF(0, 0, 340, 200))
            p.resetTransform()
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 45), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setPen(QColor("#FFFFFF") if self.isChecked() else QColor("#C9CED8"))
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        p.drawText(QRectF(0, 50, 86, 18), Qt.AlignmentFlag.AlignCenter, BOARD_NAMES[self.b])


class BoardFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.lay.addWidget(title("Tahta", self))
        row = QHBoxLayout()
        row.setSpacing(4)
        self.tiles = {}
        for b in BOARDS:
            t = BoardTile(b, self)
            t.clicked.connect(lambda _=False, bb=b: self._pick(bb))
            row.addWidget(t)
            self.tiles[b] = t
        self.lay.addLayout(row)
        self.lay.addWidget(separator(self, vertical=False))
        nav = QHBoxLayout()
        nav.setSpacing(4)
        nav.addWidget(title("Sayfa", self))
        nav.addStretch(1)
        self.prev = IconButton("chev_left", "Önceki sayfa  (PageUp)", self, size=34)
        self.prev.clicked.connect(lambda: self._nav(-1))
        self.label = QLabel(self)
        self.label.setObjectName("value")
        self.label.setMinimumWidth(52)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next = IconButton("chev_right", "Sonraki sayfa  (PageDown)", self, size=34)
        self.next.clicked.connect(lambda: self._nav(1))
        self.add = IconButton("plus", "Yeni sayfa ekle", self, size=34)
        self.add.clicked.connect(self._add)
        self.delete = IconButton("page_del", "Bu sayfayı sil", self, size=34)
        self.delete.clicked.connect(self._del)
        for w in (self.prev, self.label, self.next, self.add, self.delete):
            nav.addWidget(w)
        self.lay.addLayout(nav)

    def refresh(self):
        for b, t in self.tiles.items():
            t.setChecked(self.c.doc.board == b)
        i, n = self.c.doc.page_info()
        self.label.setText(f"{i} / {n}")
        self.prev.setEnabled(i > 1)
        self.next.setEnabled(i < n)
        self.delete.setEnabled(n > 1)

    def _pick(self, b):
        self.c.set_board(b)
        self.refresh()

    def _nav(self, d):
        self.c.go_page(d)
        self.refresh()

    def _add(self):
        self.c.new_page()
        self.refresh()

    def _del(self):
        self.c.delete_page()
        self.refresh()


def row_button(text, icon_name, parent, checkable=False, danger=False) -> QPushButton:
    b = QPushButton("  " + text, parent)
    b.setObjectName("danger" if danger else "row")
    b.setIcon(icons.icon(icon_name, "#FF8A80" if danger else "#D7DBE4"))
    b.setIconSize(QSize(20, 20))
    b.setCheckable(checkable)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return b


class PresentFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.setFixedWidth(250)
        self.lay.addWidget(title("Sunum", self))
        self.spot = row_button("Spot ışığı", "present", self, checkable=True)
        self.spot.clicked.connect(self._spot)
        self.curtain = row_button("Perde", "curtain", self, checkable=True)
        self.curtain.clicked.connect(self._curtain)
        self.lay.addWidget(self.spot)
        self.lay.addWidget(self.curtain)
        note = QLabel("Spot: tekerlekle boyutu değişir.\nPerde: üst kenarındaki tutamaktan sürükleyin.", self)
        note.setObjectName("note")
        self.lay.addWidget(note)

    def refresh(self):
        self.spot.setChecked(self.c.tool == "spot")
        self.curtain.setChecked(self.c.curtain_y is not None)

    def _spot(self):
        self.c.select_tool("pen" if self.c.tool == "spot" else "spot", from_toolbar=False)
        self.c.close_flyouts()

    def _curtain(self):
        self.c.toggle_curtain()
        self.refresh()


class MoreFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.setFixedWidth(290)
        b = row_button("Çizimi resim olarak kaydet", "image", self)
        b.clicked.connect(lambda: (self.c.close_flyouts(), self.c.export_png()))
        self.lay.addWidget(b)
        self.hide_pass = row_button("Fare modunda çizimleri gizle", "eye_off", self, checkable=True)
        self.hide_pass.clicked.connect(self._hide_pass)
        self.lay.addWidget(self.hide_pass)
        b = row_button("Araç çubuğunu ortala", "center", self)
        b.clicked.connect(lambda: (self.c.close_flyouts(), self.c.center_toolbar()))
        self.lay.addWidget(b)
        b = row_button("Klavye kısayolları", "help", self)
        b.clicked.connect(lambda: (self.c.close_flyouts(), self.c.show_help()))
        self.lay.addWidget(b)
        self.lay.addWidget(separator(self, vertical=False))
        b = row_button("Abdi Kalem'i kapat", "power", self, danger=True)
        b.clicked.connect(self.c.quit_app)
        self.lay.addWidget(b)

    def refresh(self):
        self.hide_pass.setChecked(bool(self.c.s["hide_in_pass"]))

    def _hide_pass(self):
        self.c.s["hide_in_pass"] = self.hide_pass.isChecked()
        self.c.update()


# ------------------------------------------------------------------ balon
class Bubble(QWidget):
    """Küçültülmüş hâl: sürüklenebilir yuvarlak düğme."""

    S = 58

    def __init__(self, canvas):
        super().__init__(canvas)
        self.c = canvas
        self.setFixedSize(self.S + 16, self.S + 16)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._press = None
        self._moved = False
        self._pm = icons.pixmap("pen", "#FFFFFF", 26)
        self._pm_dim = icons.pixmap("pen", "#C9CED8", 26)
        self.hide()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ctr = QPointF(self.width() / 2, self.height() / 2 - 2)
        for i in range(6):  # yumuşak gölge
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 16))
            p.drawEllipse(ctr + QPointF(0, 4), self.S / 2 + 6 - i, self.S / 2 + 6 - i)
        r = QRectF(ctr.x() - self.S / 2, ctr.y() - self.S / 2, self.S, self.S)
        if self.c.mode == "draw":
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(ACCENT))
            g.setColorAt(1, QColor(ACCENT2))
            p.setBrush(g)
            p.setPen(QPen(QColor(255, 255, 255, 90), 1.5))
        else:
            p.setBrush(QColor(23, 25, 33, 240))
            p.setPen(QPen(QColor(ACCENT), 2))
        p.drawEllipse(r)
        pm = self._pm if self.c.mode == "draw" else self._pm_dim
        p.drawPixmap(QPointF(ctr.x() - 13, ctr.y() - 13), pm)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.scenePosition().toPoint()
            self._off = self.pos() - self._press
            self._moved = False

    def mouseMoveEvent(self, e):
        if self._press is None:
            return
        pt = e.scenePosition().toPoint()
        if (pt - self._press).manhattanLength() > 5:
            self._moved = True
        if self._moved:
            self.c.move_panel(self, pt + self._off)

    def mouseReleaseEvent(self, e):
        if self._press is None:
            return
        self._press = None
        if self._moved:
            self.c.panel_moved(self)
        else:
            self.c.expand()


# ------------------------------------------------------------------ yardım
HELP_HTML = """
<div style="color:#E8EBF1; font-size:13px;">
<p style="font-size:20px; font-weight:700; margin:0 0 4px 0;">Abdi Kalem – kısayollar</p>
<p style="color:#8A91A0; margin:0 0 12px 0;">Çizim modunda geçerlidir. Kapatmak için tıklayın veya Esc.</p>
<table cellspacing="0" cellpadding="4">
<tr><td width="250"><b>F8</b> (her yerde)</td><td width="250">Çizim ⇄ Fare modu</td></tr>
<tr><td><b>Esc</b></td><td>Fare moduna geç</td></tr>
<tr><td><b>P</b> / <b>H</b> / <b>S</b></td><td>Kalem / Fosforlu / Akıllı kalem</td></tr>
<tr><td><b>F</b> / <b>L</b></td><td>Kaybolan kalem / Lazer</td></tr>
<tr><td><b>R</b> / <b>O</b> / <b>A</b> / <b>Ç</b> / <b>Ü</b></td><td>Dikdörtgen / Elips / Ok / Çizgi / Üçgen</td></tr>
<tr><td><b>T</b> / <b>E</b></td><td>Yazı / Silgi</td></tr>
<tr><td><b>Sağ tık + sürükle</b></td><td>Her araçta silgi</td></tr>
<tr><td><b>1 – 9</b></td><td>Renk seç</td></tr>
<tr><td><b>+ / −</b> veya tekerlek</td><td>Kalınlık</td></tr>
<tr><td><b>Shift</b> (şekil çizerken)</td><td>Kare, daire, 45° çizgi</td></tr>
<tr><td><b>Ctrl+Z</b> / <b>Ctrl+Y</b></td><td>Geri al / İleri al</td></tr>
<tr><td><b>Delete</b></td><td>Sayfayı temizle</td></tr>
<tr><td><b>B</b> · <b>PageUp/PageDown</b></td><td>Tahta değiştir · Sayfalar</td></tr>
<tr><td><b>G</b> · <b>K</b> · <b>M</b></td><td>Gizle/göster · Perde · Spot ışığı</td></tr>
<tr><td><b>Ctrl+S</b></td><td>Ekran görüntüsü (Resimler/Abdi Kalem)</td></tr>
<tr><td><b>F1</b></td><td>Bu yardım</td></tr>
</table>
<p style="color:#AEB4C0; margin-top:12px;">İpucu: Normal kalemle çizip sonunda yarım saniye bekleyerek
bırakırsanız çizim düzgün şekle dönüşür.</p>
</div>
"""


class HelpPanel(QFrame):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.c = canvas
        self.setObjectName("help")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lb = QLabel(HELP_HTML, self)
        lb.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(lb)
        shadow(self, 40, 10, 140)
        self.hide()

    def mousePressEvent(self, e):
        self.hide()
