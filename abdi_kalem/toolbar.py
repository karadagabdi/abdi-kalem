"""Abdi Kalem – alt araç çubuğu ve küçültülmüş hâli (balon)."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QToolButton, QWidget

from . import icons, render, theme, tools
from .widgets import BUTTON_SIZE, HintMixin, IconButton, add_shadow, separator


def accent_gradient(rect: QRectF) -> QLinearGradient:
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, QColor(theme.ACCENT))
    g.setColorAt(1, QColor(theme.ACCENT2))
    return g


class ModeSwitch(QWidget):
    """[ ✏ Çiz | 🖱 Fare ] iki parçalı anahtar."""

    WIDTH, HEIGHT = 128, 40
    ICON = 18
    SEGMENTS = (("draw", "pen", "Çiz"), ("pass", "pointer", "Fare"))

    def __init__(self, parent: QWidget, canvas):
        super().__init__(parent)
        self.canvas = canvas
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.draw_mode = False
        self._hover: int | None = None
        self._icons = {(name, on): icons.pixmap(name, "#FFFFFF" if on else theme.TEXT_DIM, self.ICON)
                       for _, name, _ in self.SEGMENTS for on in (True, False)}

    def set_draw(self, on: bool):
        self.draw_mode = on
        self.update()

    def _segment_at(self, x: float) -> int:
        return 0 if x < self.WIDTH / 2 else 1

    def mouseMoveEvent(self, e):
        hover = self._segment_at(e.position().x())
        if hover != self._hover:
            self._hover = hover
            self.update()

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.canvas.set_mode(self.SEGMENTS[self._segment_at(e.position().x())][0])

    def paintEvent(self, e):
        with render.painting(self) as p:
            background = QPainterPath()
            background.addRoundedRect(QRectF(0.5, 0.5, self.WIDTH - 1, self.HEIGHT - 1), 12, 12)
            p.fillPath(background, QColor(255, 255, 255, 14))
            active = 0 if self.draw_mode else 1
            self._fill_segment(p, active, accent_gradient(self._segment_rect(active)) if self.draw_mode
                               else QColor(theme.SWITCH_IDLE))
            if self._hover is not None and self._hover != active:
                self._fill_segment(p, self._hover, QColor(255, 255, 255, 18))
            font = p.font()
            font.setPixelSize(13)
            font.setWeight(font.Weight.DemiBold)
            p.setFont(font)
            for i, (_, icon_name, label) in enumerate(self.SEGMENTS):
                self._paint_label(p, self._segment_rect(i), icon_name, label, i == active)

    def _segment_rect(self, i: int) -> QRectF:
        half = (self.WIDTH - 6) / 2
        return QRectF(3 + i * half, 3, half, self.HEIGHT - 6)

    def _fill_segment(self, p: QPainter, i: int, brush):
        path = QPainterPath()
        path.addRoundedRect(self._segment_rect(i), 9, 9)
        p.fillPath(path, brush)

    def _paint_label(self, p: QPainter, rect: QRectF, icon_name: str, label: str, on: bool):
        text_w = p.fontMetrics().horizontalAdvance(label)
        x = rect.x() + (rect.width() - (self.ICON + 6 + text_w)) / 2
        p.drawPixmap(QPointF(x, (self.HEIGHT - self.ICON) / 2), self._icons[(icon_name, on)])
        p.setPen(QColor("#FFFFFF") if on else QColor(theme.TEXT_DIM))
        p.drawText(QRectF(x + self.ICON + 6, 0, text_w + 4, self.HEIGHT), Qt.AlignmentFlag.AlignVCenter, label)


class ColorButton(HintMixin, QToolButton):
    """Seçili rengi ve kalınlığı gösteren yuvarlak düğme."""

    def __init__(self, parent: QWidget, canvas):
        super().__init__(parent)
        self.canvas = canvas
        self.hint = "Renk ve kalınlık"
        self.setFixedSize(BUTTON_SIZE, BUTTON_SIZE)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        super().paintEvent(e)
        with render.painting(self) as p:
            center = QPointF(BUTTON_SIZE / 2, BUTTON_SIZE / 2)
            p.setPen(QPen(QColor(255, 255, 255, 70), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(center, 14, 14)
            p.setPen(QPen(QColor(0, 0, 0, 90), 1))
            p.setBrush(QColor(self.canvas.color))
            width = self.canvas.width_value()
            radius = 11 if width is None else max(4.0, min(11.0, 3 + width / 3))  # kalınlığı ima eder
            p.drawEllipse(center, radius, radius)


class Grip(QWidget):
    """Araç çubuğunu sürükleme tutamağı; çift tık ortalar."""

    def __init__(self, parent: QWidget, canvas, target: QWidget):
        super().__init__(parent)
        self.canvas = canvas
        self.target = target
        self.setFixedSize(16, BUTTON_SIZE)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self._offset = None
        self._icon = icons.pixmap("grip", "#6B7280", 18)

    def paintEvent(self, e):
        with render.painting(self) as p:
            p.drawPixmap(QPointF(-1, 11), self._icon)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.canvas.close_flyouts()
            self._offset = self.target.pos() - e.scenePosition().toPoint()

    def mouseMoveEvent(self, e):
        if self._offset is not None:
            self.canvas.move_panel(self.target, e.scenePosition().toPoint() + self._offset)

    def mouseReleaseEvent(self, e):
        if self._offset is not None:
            self._offset = None
            self.canvas.panel_moved(self.target)

    def mouseDoubleClickEvent(self, e):
        self.canvas.center_toolbar()


class Toolbar(QFrame):
    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.setObjectName("panel")
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(6, 7, 10, 7)
        self._layout.setSpacing(3)

        self._layout.addWidget(Grip(self, canvas, self))
        self.mode = ModeSwitch(self, canvas)
        self._layout.addWidget(self.mode)
        self._layout.addSpacing(4)
        self._separator()

        self.tool_buttons: dict[str, IconButton] = {}
        for tool_id in tools.TOOLBAR_PENS:
            self._tool_button(tool_id)
        self._separator()
        self.shapes = self._button("shapes", "Şekiller", lambda: self._flyout("shapes", self.shapes), True)
        for tool_id in ("text", "eraser"):
            self._tool_button(tool_id)
        self._separator()

        self.color = ColorButton(self, canvas)
        self.color.clicked.connect(lambda: self._flyout("style", self.color))
        self._layout.addWidget(self.color)
        self._separator()

        self.undo = self._button("undo", "Geri al  (Ctrl+Z)", canvas.undo)
        self.redo = self._button("redo", "İleri al  (Ctrl+Y)", canvas.redo)
        self.trash = self._button("trash", "Sayfayı temizle  (Delete)", canvas.clear_page)
        self._separator()

        self.board = self._button("board", "Tahta ve sayfalar", lambda: self._flyout("board", self.board), True)
        self.present = self._button("present", "Sunum: spot ışığı ve perde",
                                    lambda: self._flyout("present", self.present), True)
        self.eye = self._button("eye", "Çizimleri gizle / göster  (G)", canvas.toggle_visible)
        self._separator()

        self._button("camera", "Ekran görüntüsü al  (Ctrl+S)", canvas.screenshot)
        self.more = self._button("more", "Diğer", lambda: self._flyout("more", self.more), True)
        self._button("collapse", "Küçült", canvas.collapse)
        add_shadow(self)

    def _button(self, icon_name: str, hint: str, slot, checkable: bool = False) -> IconButton:
        button = IconButton(icon_name, hint, self, checkable=checkable)
        button.clicked.connect(lambda _checked=False: slot())
        self._layout.addWidget(button)
        return button

    def _tool_button(self, tool_id: str):
        spec = tools.tool(tool_id)
        self.tool_buttons[tool_id] = self._button(spec.icon, tools.hint(tool_id),
                                                  lambda: self.canvas.select_tool(tool_id), True)

    def _separator(self):
        self._layout.addWidget(separator(self))

    def _flyout(self, name: str, anchor: QWidget):
        self.canvas.toggle_flyout(name, anchor)

    def sync(self):
        """Düğmelerin seçili/etkin hâllerini canvas'ın durumuna eşitler."""
        c = self.canvas
        self.mode.set_draw(c.mode == "draw")
        for tool_id, button in self.tool_buttons.items():
            button.setChecked(c.tool == tool_id)
        shape_selected = c.tool in tools.SHAPE_TOOLS
        self.shapes.setChecked(shape_selected or c.is_flyout_open("shapes"))
        self.shapes.set_icon(tools.tool(c.tool).icon if shape_selected else "shapes")
        self.color.update()
        self.undo.setEnabled(c.can_undo)
        self.redo.setEnabled(c.can_redo)
        self.trash.setEnabled(c.page_has_items)
        self.eye.set_icon("eye" if c.drawings_visible else "eye_off")
        self.board.setChecked(c.board != "seffaf" or c.is_flyout_open("board"))
        self.present.setChecked(c.tool == "spot" or c.curtain_active or c.is_flyout_open("present"))
        self.more.setChecked(c.is_flyout_open("more"))


class Bubble(QWidget):
    """Küçültülmüş hâl: sürüklenebilir yuvarlak düğme; tıklayınca araç çubuğu açılır."""

    SIZE = 58
    MARGIN = 8               # gölge payı
    DRAG_THRESHOLD = 5

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.setFixedSize(self.SIZE + 2 * self.MARGIN, self.SIZE + 2 * self.MARGIN)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._press = None
        self._offset = None
        self._dragged = False
        self._icons = {True: icons.pixmap("pen", "#FFFFFF", 26), False: icons.pixmap("pen", theme.TEXT, 26)}
        self.hide()

    def paintEvent(self, e):
        drawing = self.canvas.mode == "draw"
        with render.painting(self) as p:
            center = QPointF(self.width() / 2, self.height() / 2 - 2)
            radius = self.SIZE / 2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 16))
            for i in range(6):  # yumuşak gölge
                p.drawEllipse(center + QPointF(0, 4), radius + 6 - i, radius + 6 - i)
            rect = QRectF(center.x() - radius, center.y() - radius, self.SIZE, self.SIZE)
            if drawing:
                p.setBrush(accent_gradient(rect))
                p.setPen(QPen(QColor(255, 255, 255, 90), 1.5))
            else:
                p.setBrush(QColor(23, 25, 33, 240))
                p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.drawEllipse(rect)
            p.drawPixmap(QPointF(center.x() - 13, center.y() - 13), self._icons[drawing])

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.scenePosition().toPoint()
            self._offset = self.pos() - self._press
            self._dragged = False

    def mouseMoveEvent(self, e):
        if self._press is None:
            return
        point = e.scenePosition().toPoint()
        self._dragged |= (point - self._press).manhattanLength() > self.DRAG_THRESHOLD
        if self._dragged:
            self.canvas.move_panel(self, point + self._offset)

    def mouseReleaseEvent(self, e):
        if self._press is None:
            return
        self._press = None
        if self._dragged:
            self.canvas.panel_moved(self)
        else:
            self.canvas.expand()
