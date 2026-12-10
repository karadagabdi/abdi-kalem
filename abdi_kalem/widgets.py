"""Abdi Kalem – araç çubuğu ve panellerin ortak küçük parçaları."""
from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QLabel, QPushButton, QToolButton, QWidget

from . import icons, theme

BUTTON_SIZE = 40
ICON_SIZE = 22


def add_shadow(w: QWidget, blur: int = 30, dy: int = 8, alpha: int = 120):
    effect = QGraphicsDropShadowEffect(w)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    effect.setColor(QColor(0, 0, 0, alpha))
    w.setGraphicsEffect(effect)


def separator(parent: QWidget, vertical: bool = True) -> QFrame:
    line = QFrame(parent)
    if vertical:
        line.setFixedSize(1, 26)
    else:
        line.setFixedHeight(1)
    line.setStyleSheet("background: rgba(255,255,255,26);")
    return line


def section_title(text: str, parent: QWidget) -> QLabel:
    label = QLabel(text.upper(), parent)
    label.setObjectName("title")
    return label


def value_label(parent: QWidget) -> QLabel:
    label = QLabel(parent)
    label.setObjectName("value")
    return label


class HintMixin:
    """Fare üstüne gelince ``canvas`` üzerinde ipucu gösterir (Qt araç ipucu penceresi açmaz)."""

    hint = ""

    def enterEvent(self, e):
        canvas = self.window()
        if self.hint and hasattr(canvas, "show_hint"):
            canvas.show_hint(self)
        super().enterEvent(e)

    def leaveEvent(self, e):
        canvas = self.window()
        if hasattr(canvas, "hide_hint"):
            canvas.hide_hint()
        super().leaveEvent(e)


class IconButton(HintMixin, QToolButton):
    def __init__(self, icon_name: str, hint: str, parent: QWidget, checkable: bool = False,
                 size: int = BUTTON_SIZE):
        super().__init__(parent)
        self.hint = hint
        self.setFixedSize(size, size)
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setCheckable(checkable)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_icon(icon_name)

    def set_icon(self, name: str):
        self.setIcon(icons.icon(name))


def row_button(text: str, icon_name: str, parent: QWidget, checkable: bool = False,
               danger: bool = False) -> QPushButton:
    """Panellerdeki simgeli, tam genişlik metin düğmesi."""
    button = QPushButton("  " + text, parent)
    button.setObjectName("danger" if danger else "row")
    button.setIcon(icons.icon(icon_name, theme.DANGER if danger else theme.TEXT))
    button.setIconSize(QSize(20, 20))
    button.setCheckable(checkable)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return button
