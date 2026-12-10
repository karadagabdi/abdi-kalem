"""Abdi Kalem – araç çubuğundan açılan paneller ve yardım ekranı.

Paneller ayarlara doğrudan yazmaz; ``canvas``'ın doğrulayan metotlarını çağırır
ve ``refresh()`` ile canvas'ın o anki durumunu gösterir.
"""
from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QToolButton,
                             QVBoxLayout, QWidget)

from . import render, tools
from .model import BOARD_NAMES, BOARDS
from .settings import ERASER_MODES, FADE_RANGE, PALETTE, WIDTH_RANGES
from .widgets import HintMixin, IconButton, add_shadow, row_button, section_title, separator, value_label

ERASER_LABELS = {"parca": "Parça silgi", "nesne": "Nesne silgisi"}
PREVIEW_MAX_WIDTH = 30       # önizlemede çizgi en fazla bu kalınlıkta gösterilir
PREVIEW_MAX_TEXT = 34        # … yazı en fazla bu boyutta
PREVIEW_MAX_ERASER = 40      # … silgi dairesi en fazla bu çapta
WAVE_MARGIN, WAVE_POINTS, WAVE_AMPLITUDE = 18, 40, 9   # örnek dalga çizgisi
SWATCHES_PER_ROW = 8
HUE_SATURATION, HUE_VALUE = 220, 245


class Flyout(QFrame):
    """Araç çubuğunun üstünde açılan panel."""

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.setObjectName("panel")
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 14)
        self.body.setSpacing(8)
        add_shadow(self, 28, 6, 110)
        self.hide()

    def refresh(self):
        """Canvas'ın güncel durumunu gösterir (açılırken ve durum değişince çağrılır)."""


class TitledSlider(QWidget):
    """"BAŞLIK ......... değer" satırı ve altında kaydırıcı."""

    def __init__(self, parent: QWidget, title: str, lo: int, hi: int, on_change):
        super().__init__(parent)
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 6, 0, 0)
        self.column.setSpacing(8)
        row = QHBoxLayout()
        self.title = section_title(title, self)
        self.value = value_label(self)
        row.addWidget(self.title)
        row.addStretch(1)
        row.addWidget(self.value)
        self.column.addLayout(row)
        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(lo, hi)
        self.slider.valueChanged.connect(on_change)
        self.column.addWidget(self.slider)


# ------------------------------------------------------------------ stil
class Swatch(QToolButton):
    def __init__(self, color: str, parent: QWidget, size: int = 28):
        super().__init__(parent)
        self.color = color
        self.selected = False
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, e):
        with render.painting(self) as p:
            s = self.width()
            center = QPointF(s / 2, s / 2)
            if self.selected:
                p.setPen(QPen(QColor("#FFFFFF"), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(center, s / 2 - 1.5, s / 2 - 1.5)
            p.setPen(QPen(QColor(255, 255, 255, 50), 1))
            p.setBrush(QColor(self.color))
            radius = s / 2 - (5 if self.selected else 3) + (1 if self.underMouse() and not self.selected else 0)
            p.drawEllipse(center, radius, radius)


class StrokePreview(QWidget):
    """Seçili araç, renk ve kalınlıkla örnek çizim."""

    def __init__(self, parent: QWidget, canvas):
        super().__init__(parent)
        self.canvas = canvas
        self.setFixedHeight(46)

    def paintEvent(self, e):
        c = self.canvas
        with render.painting(self) as p:
            area = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            clip = QPainterPath()
            clip.addRoundedRect(area, 10, 10)
            dark = c.board in render.DARK_BOARDS or QColor(c.color).lightnessF() > 0.75
            p.fillPath(clip, QColor("#2A2E3A") if dark else QColor("#ECEEF2"))
            p.setClipPath(clip)
            width = c.width_value() or 4
            if c.tool == "eraser":
                self._paint_eraser(p, area, width)
            elif c.tool == "text":
                p.setFont(render.text_font(min(width, PREVIEW_MAX_TEXT)))
                p.setPen(QColor(c.color))
                p.drawText(area, Qt.AlignmentFlag.AlignCenter, "Abdi Kalem")
            else:
                span = area.width() - 2 * WAVE_MARGIN
                wave = [(WAVE_MARGIN + i * span / WAVE_POINTS,
                         area.center().y() + math.sin(i / WAVE_POINTS * math.tau) * WAVE_AMPLITUDE)
                        for i in range(WAVE_POINTS + 1)]
                kind = "highlighter" if c.tool == "highlighter" else "pen"
                render.draw_points(p, wave, c.color, min(width, PREVIEW_MAX_WIDTH), kind)

    @staticmethod
    def _paint_eraser(p: QPainter, area: QRectF, width: float):
        p.setPen(QPen(QColor("#8A91A0"), 1.5, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        d = min(width, PREVIEW_MAX_ERASER)
        p.drawEllipse(area.center(), d / 2, d / 2)


class StyleFlyout(Flyout):
    """Renk, kalınlık ve araca özel ayarlar."""

    def __init__(self, canvas):
        super().__init__(canvas)
        self.setFixedWidth(300)
        self._updating = False   # refresh sırasında kaydırıcı sinyalleri yok sayılır
        self._build_colors()
        self._build_width()
        self.fade = TitledSlider(self, "Kaybolma süresi", *FADE_RANGE, self._on_fade)
        self.body.addWidget(self.fade)
        self._build_eraser_modes()
        self.note = QLabel(self)
        self.note.setObjectName("note")
        self.note.setWordWrap(True)
        self.body.addWidget(self.note)

    def _build_colors(self):
        self.body.addWidget(section_title("Renk", self))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.swatches = []
        for i, color in enumerate(PALETTE):
            swatch = Swatch(color, self)
            swatch.clicked.connect(lambda _=False, c=color: self.canvas.set_color(c))
            grid.addWidget(swatch, i // SWATCHES_PER_ROW, i % SWATCHES_PER_ROW)
            self.swatches.append(swatch)
        self.body.addLayout(grid)
        self.hue = QSlider(Qt.Orientation.Horizontal, self)
        self.hue.setObjectName("hue")
        self.hue.setRange(0, 359)
        self.hue.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hue.valueChanged.connect(self._on_hue)
        self.body.addWidget(self.hue)

    def _build_width(self):
        self.thickness = TitledSlider(self, "Kalınlık", 1, 40, self._on_width)
        self.preview = StrokePreview(self.thickness, self.canvas)
        self.thickness.column.addWidget(self.preview)
        self.body.addWidget(self.thickness)

    def _build_eraser_modes(self):
        self.eraser_box = QWidget(self)
        row = QHBoxLayout(self.eraser_box)
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(6)
        self.eraser_buttons = {}
        for mode in ERASER_MODES:
            button = QPushButton(ERASER_LABELS[mode], self.eraser_box)
            button.setObjectName("seg")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, m=mode: self.canvas.set_eraser_mode(m))
            row.addWidget(button)
            self.eraser_buttons[mode] = button
        self.body.addWidget(self.eraser_box)

    def refresh(self):
        c = self.canvas
        self._updating = True
        current = QColor(c.color)
        for swatch in self.swatches:
            swatch.selected = QColor(swatch.color) == current
            swatch.update()
        if current.hsvHue() >= 0:
            self.hue.setValue(current.hsvHue())
        self._refresh_width()
        self.fade.setVisible(c.tool == "fade")
        self.fade.slider.setValue(c.fade_secs)
        self.fade.value.setText(f"{c.fade_secs} sn")
        self.eraser_box.setVisible(c.tool == "eraser")
        for mode, button in self.eraser_buttons.items():
            button.setChecked(c.eraser_mode == mode)
        note = tools.tool(c.tool).note
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.preview.update()
        self._updating = False
        self.adjustSize()

    def _refresh_width(self):
        key = self.canvas.width_key()
        self.thickness.setVisible(key is not None)
        if key is None:
            return
        title = {"text": "Yazı boyutu", "eraser": "Silgi boyutu"}.get(key, "Kalınlık")
        self.thickness.title.setText(title.upper())
        self.thickness.slider.setRange(*WIDTH_RANGES[key])
        value = int(round(self.canvas.width_value()))
        self.thickness.slider.setValue(value)
        self.thickness.value.setText(f"{value} px")

    def _on_hue(self, hue: int):
        if not self._updating:
            self.canvas.set_color(QColor.fromHsv(hue, HUE_SATURATION, HUE_VALUE).name())

    def _on_width(self, value: int):
        if not self._updating:
            self.canvas.set_width(value)

    def _on_fade(self, secs: int):
        if not self._updating:
            self.canvas.set_fade_secs(secs)
            self.fade.value.setText(f"{secs} sn")


# --------------------------------------------------------------- şekiller
class ShapesFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.body.addWidget(section_title("Şekiller", self))
        row = QHBoxLayout()
        row.setSpacing(4)
        self.buttons = {}
        for tool_id in tools.SHAPE_TOOLS:
            button = IconButton(tools.tool(tool_id).icon, tools.hint(tool_id), self, checkable=True, size=44)
            button.clicked.connect(lambda _=False, t=tool_id: self._pick(t))
            row.addWidget(button)
            self.buttons[tool_id] = button
        row.addSpacing(4)
        row.addWidget(separator(self))
        row.addSpacing(4)
        self.fill = IconButton("fill", "Dolgulu şekil", self, checkable=True, size=44)
        self.fill.clicked.connect(lambda checked: self.canvas.set_fill(checked))
        row.addWidget(self.fill)
        self.body.addLayout(row)
        note = QLabel("Shift basılıyken: kare, daire, 45° çizgi", self)
        note.setObjectName("note")
        self.body.addWidget(note)

    def refresh(self):
        for tool_id, button in self.buttons.items():
            button.setChecked(self.canvas.tool == tool_id)
        self.fill.setChecked(self.canvas.fill)

    def _pick(self, tool_id: str):
        self.canvas.select_tool(tool_id, from_toolbar=False)
        self.canvas.close_flyouts()


# ------------------------------------------------------------------ tahta
class BoardTile(HintMixin, QToolButton):
    WIDTH, HEIGHT = 86, 72
    PREVIEW = QRectF(9, 7, 68, 40)
    PREVIEW_SCALE = 0.2
    CHECKER = 8

    def __init__(self, board: str, parent: QWidget):
        super().__init__(parent)
        self.board = board
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        super().paintEvent(e)
        with render.painting(self) as p:
            r = self.PREVIEW
            outline = QPainterPath()
            outline.addRoundedRect(r, 6, 6)
            p.setClipPath(outline)
            if self.board == "seffaf":
                self._paint_checker(p, r)
            else:
                p.translate(r.topLeft())
                p.scale(self.PREVIEW_SCALE, self.PREVIEW_SCALE)
                render.draw_board(p, self.board, QRectF(0, 0, r.width() / self.PREVIEW_SCALE,
                                                        r.height() / self.PREVIEW_SCALE))
                p.resetTransform()
            p.setClipping(False)
            p.setPen(QPen(QColor(255, 255, 255, 45), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(outline)
            p.setPen(QColor("#FFFFFF") if self.isChecked() else QColor("#C9CED8"))
            font = p.font()
            font.setPixelSize(11)
            p.setFont(font)
            p.drawText(QRectF(0, 50, self.WIDTH, 18), Qt.AlignmentFlag.AlignCenter, BOARD_NAMES[self.board])

    def _paint_checker(self, p: QPainter, r: QRectF):
        """Şeffaflığı gösteren dama deseni."""
        n = self.CHECKER
        for i in range(0, int(r.width()), n):
            for j in range(0, int(r.height()), n):
                dark = (i + j) // n % 2
                p.fillRect(QRectF(r.x() + i, r.y() + j, n, n), QColor("#3A3F4C") if dark else QColor("#2C303B"))


class BoardFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.body.addWidget(section_title("Tahta", self))
        row = QHBoxLayout()
        row.setSpacing(4)
        self.tiles = {}
        for board in BOARDS:
            tile = BoardTile(board, self)
            tile.clicked.connect(lambda _=False, b=board: self.canvas.set_board(b))
            row.addWidget(tile)
            self.tiles[board] = tile
        self.body.addLayout(row)
        self.body.addWidget(separator(self, vertical=False))
        self._build_page_nav()

    def _build_page_nav(self):
        nav = QHBoxLayout()
        nav.setSpacing(4)
        nav.addWidget(section_title("Sayfa", self))
        nav.addStretch(1)
        self.prev = IconButton("chev_left", "Önceki sayfa  (PageUp)", self, size=34)
        self.prev.clicked.connect(lambda: self.canvas.go_page(-1))
        self.label = value_label(self)
        self.label.setMinimumWidth(52)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.next = IconButton("chev_right", "Sonraki sayfa  (PageDown)", self, size=34)
        self.next.clicked.connect(lambda: self.canvas.go_page(1))
        add = IconButton("plus", "Yeni sayfa ekle", self, size=34)
        add.clicked.connect(self.canvas.new_page)
        self.delete = IconButton("page_del", "Bu sayfayı sil", self, size=34)
        self.delete.clicked.connect(self.canvas.delete_page)
        for w in (self.prev, self.label, self.next, add, self.delete):
            nav.addWidget(w)
        self.body.addLayout(nav)

    def refresh(self):
        for board, tile in self.tiles.items():
            tile.setChecked(self.canvas.board == board)
        index, count = self.canvas.page_info()
        self.label.setText(f"{index} / {count}")
        self.prev.setEnabled(index > 1)
        self.next.setEnabled(index < count)
        self.delete.setEnabled(count > 1)


# ------------------------------------------------------------------ sunum
class PresentFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.setFixedWidth(250)
        self.body.addWidget(section_title("Sunum", self))
        self.spot = row_button("Spot ışığı", "present", self, checkable=True)
        self.spot.clicked.connect(self._toggle_spot)
        self.curtain = row_button("Perde", "curtain", self, checkable=True)
        self.curtain.clicked.connect(self.canvas.toggle_curtain)
        self.body.addWidget(self.spot)
        self.body.addWidget(self.curtain)
        note = QLabel("Spot: tekerlekle boyutu değişir.\nPerde: üst kenarındaki tutamaktan sürükleyin.", self)
        note.setObjectName("note")
        self.body.addWidget(note)

    def refresh(self):
        self.spot.setChecked(self.canvas.tool == "spot")
        self.curtain.setChecked(self.canvas.curtain_active)

    def _toggle_spot(self):
        self.canvas.select_tool("pen" if self.canvas.tool == "spot" else "spot", from_toolbar=False)
        self.canvas.close_flyouts()


# ------------------------------------------------------------------ diğer
class MoreFlyout(Flyout):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.setFixedWidth(290)
        self._row("Çizimi resim olarak kaydet", "image", canvas.export_png)
        self.hide_in_pass = row_button("Fare modunda çizimleri gizle", "eye_off", self, checkable=True)
        self.hide_in_pass.clicked.connect(lambda checked: self.canvas.set_hide_in_pass(checked))
        self.body.addWidget(self.hide_in_pass)
        self._row("Araç çubuğunu ortala", "center", canvas.center_toolbar)
        self._row("Klavye kısayolları", "help", canvas.show_help)
        self.body.addWidget(separator(self, vertical=False))
        quit_button = row_button("Abdi Kalem'i kapat", "power", self, danger=True)
        quit_button.clicked.connect(canvas.quit_app)
        self.body.addWidget(quit_button)

    def _row(self, text: str, icon_name: str, action):
        """Paneli kapatıp ``action``'ı çalıştıran satır."""
        button = row_button(text, icon_name, self)
        button.clicked.connect(lambda: self._close_then(action))
        self.body.addWidget(button)

    def _close_then(self, action):
        self.canvas.close_flyouts()
        action()

    def refresh(self):
        self.hide_in_pass.setChecked(self.canvas.hide_in_pass)


FLYOUTS = {"style": StyleFlyout, "shapes": ShapesFlyout, "board": BoardFlyout,
           "present": PresentFlyout, "more": MoreFlyout}


# ------------------------------------------------------------------ yardım
def _tool_rows() -> list[tuple[str, str]]:
    """Araç kısayolları tools.py'den üretilir; böylece yardım metni hiç eskimez."""
    groups = (("freehand", "pointer"), ("shape",), ("edit",))
    rows = []
    for group in groups:
        specs = [t for t in tools.TOOLS if t.group in group]
        rows.append((" / ".join(f"<b>{t.key}</b>" for t in specs), " / ".join(t.short for t in specs)))
    return rows


OTHER_ROWS = (
    ("<b>Sağ tık + sürükle</b>", "Her araçta silgi"),
    ("<b>1 – 9</b>", "Renk seç"),
    ("<b>+ / −</b> veya tekerlek", "Kalınlık"),
    ("<b>Shift</b> (şekil çizerken)", "Kare, daire, 45° çizgi"),
    ("<b>Ctrl+Z</b> / <b>Ctrl+Y</b>", "Geri al / İleri al"),
    ("<b>Delete</b>", "Sayfayı temizle"),
    ("<b>B</b> · <b>PageUp/PageDown</b>", "Tahta değiştir · Sayfalar"),
    ("<b>G</b> · <b>K</b> · <b>{spot}</b>", "Gizle/göster · Perde · Spot ışığı"),
    ("<b>Ctrl+S</b>", "Ekran görüntüsü (Resimler/Abdi Kalem)"),
    ("<b>F1</b>", "Bu yardım"),
)


def help_html() -> str:
    rows = [("<b>F8</b> (her yerde)", "Çizim ⇄ Fare modu"), ("<b>Esc</b>", "Fare moduna geç")]
    rows += _tool_rows()
    rows += [(k.format(spot=tools.tool("spot").key), v) for k, v in OTHER_ROWS]
    table = "".join(f'<tr><td width="260">{k}</td><td width="280">{v}</td></tr>' for k, v in rows)
    return f"""
<div style="color:#E8EBF1; font-size:13px;">
<p style="font-size:20px; font-weight:700; margin:0 0 4px 0;">Abdi Kalem – kısayollar</p>
<p style="color:#8A91A0; margin:0 0 12px 0;">Çizim modunda geçerlidir. Kapatmak için tıklayın veya Esc.</p>
<table cellspacing="0" cellpadding="4">{table}</table>
<p style="color:#AEB4C0; margin-top:12px;">İpucu: Normal kalemle çizip sonunda yarım saniye bekleyerek
bırakırsanız çizim düzgün şekle dönüşür.</p>
</div>"""


class HelpPanel(QFrame):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.setObjectName("help")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        label = QLabel(help_html(), self)
        label.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(label)
        add_shadow(self, 40, 10, 140)
        self.hide()

    def mousePressEvent(self, e):
        self.hide()
