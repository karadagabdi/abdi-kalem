"""Abdi Kalem – çizimlerin üstündeki geçici katmanlar.

Lazer izi, spot ışığı, perde ve kısa bildirimler (toast). Hepsi yalnızca
çizer; ne zaman gösterileceğine ``canvas`` karar verir.
"""
from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from . import theme
from .render import with_alpha

# ------------------------------------------------------------------ lazer
TRAIL_LIFE = 0.55            # izin sönme süresi (sn)
LASER_GLOW_R = 18            # imleçteki parıltının yarıçapı
TRAIL_GLOW = ((16, 0.16), (8, 0.35), (3.5, 1.0))  # (kalınlık, opaklık) dıştan içe


class LaserTrail:
    def __init__(self):
        self.points: list[tuple[float, float, float]] = []  # (x, y, zaman)

    def __bool__(self):
        return bool(self.points)

    def add(self, x: float, y: float, t: float):
        self.points.append((x, y, t))

    def clear(self):
        self.points.clear()

    def bounds(self) -> QRectF:
        xs = [x for x, _, _ in self.points]
        ys = [y for _, y, _ in self.points]
        m = TRAIL_GLOW[0][0]
        return QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)

    def prune(self, now: float):
        self.points = [p for p in self.points if now - p[2] < TRAIL_LIFE]

    def paint(self, p: QPainter, now: float):
        for (x0, y0, _), (x1, y1, t1) in zip(self.points, self.points[1:]):
            fade = 1 - (now - t1) / TRAIL_LIFE
            if fade <= 0:
                continue
            for width, alpha in TRAIL_GLOW:
                p.setPen(QPen(with_alpha(theme.LASER, alpha * fade), width * (0.5 + fade / 2),
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


def laser_dot_rect(pos: QPointF) -> QRectF:
    r = LASER_GLOW_R + 2
    return QRectF(pos.x() - r, pos.y() - r, 2 * r, 2 * r)


def paint_laser_dot(p: QPainter, pos: QPointF):
    g = QRadialGradient(pos, LASER_GLOW_R)
    g.setColorAt(0, QColor(255, 255, 255, 255))
    g.setColorAt(0.18, QColor(255, 80, 80, 255))
    g.setColorAt(0.45, QColor(255, 45, 45, 140))
    g.setColorAt(1, QColor(255, 45, 45, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(pos, LASER_GLOW_R, LASER_GLOW_R)


# -------------------------------------------------------------- spot ışığı
SPOT_EDGE = 26               # aydınlık daireden karanlığa geçiş genişliği
SPOT_DARKNESS = 205


def spot_rect(pos: QPointF, radius: float) -> QRectF:
    r = radius + SPOT_EDGE + 4
    return QRectF(pos.x() - r, pos.y() - r, 2 * r, 2 * r)


def paint_spot(p: QPainter, full: QRectF, pos: QPointF, radius: float):
    g = QRadialGradient(pos, radius + SPOT_EDGE)
    g.setColorAt(0, QColor(0, 0, 0, 0))
    g.setColorAt(radius / (radius + SPOT_EDGE), QColor(0, 0, 0, 0))
    g.setColorAt(1, QColor(0, 0, 0, SPOT_DARKNESS))
    p.fillRect(full, g)


# ------------------------------------------------------------------- perde
CURTAIN_HANDLE_H = 44        # perdenin üstündeki sürükleme bölgesi
CURTAIN_FOLD_STEP = 46       # kumaş kıvrımı çizgileri arası
CURTAIN_LABEL_MIN_H = 120    # açıklama yazısı ancak bu yükseklikten sonra


def curtain_handle(y: float, width: float) -> QRectF:
    return QRectF(0, y, width, CURTAIN_HANDLE_H)


def paint_curtain(p: QPainter, full: QRectF, y: float):
    area = QRectF(0, y, full.width(), full.height() - y)
    if area.height() <= 0:
        return
    g = QLinearGradient(0, y, 0, full.height())
    g.setColorAt(0, QColor("#1B1F2A"))
    g.setColorAt(1, QColor("#10131A"))
    p.fillRect(area, g)
    p.setPen(QPen(QColor(255, 255, 255, 25), 1))
    for x in range(0, int(full.width()), CURTAIN_FOLD_STEP):
        p.drawLine(QPointF(x, y + CURTAIN_HANDLE_H), QPointF(x, full.height()))
    bar = QPainterPath()
    bar.addRoundedRect(QRectF(full.width() / 2 - 70, y + 14, 140, 8), 4, 4)
    p.fillPath(bar, QColor(255, 255, 255, 170))
    if area.height() > CURTAIN_LABEL_MIN_H:
        f = p.font()
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 110))
        p.drawText(QRectF(0, y + 30, full.width(), 30), Qt.AlignmentFlag.AlignCenter,
                   "Perde – tutamaktan aşağı sürükleyin")


# --------------------------------------------------------------- bildirim
TOAST_LIFE = 1.5
TOAST_FADE_IN = 0.12
TOAST_FADE_OUT = 0.35
TOAST_TOP = 34               # ekran ortasındaki bildirimin üst boşluğu
TOAST_MARGIN = 4             # yeniden çizilecek alan payı


@dataclass
class Toast:
    text: str
    started: float
    life: float
    rect: QRectF
    font: QFont
    anchored: bool           # bir şeklin yanında mı (True), ekran ortasında mı

    def opacity(self, now: float) -> float:
        age = now - self.started
        if age < TOAST_FADE_IN:
            return age / TOAST_FADE_IN
        return min(1.0, max(0.0, (self.life - age) / TOAST_FADE_OUT))

    def dirty_rect(self) -> QRectF:
        m = TOAST_MARGIN
        return self.rect.adjusted(-m, -m, m, m)


class Toasts:
    def __init__(self):
        self.items: list[Toast] = []

    def __bool__(self):
        return bool(self.items)

    def clear(self):
        self.items.clear()

    def show(self, text: str, now: float, screen_width: float, at: QPointF | None = None,
             life: float = TOAST_LIFE) -> Toast:
        f = QFont()
        f.setPixelSize(14 if at is None else 13)
        f.setWeight(QFont.Weight.DemiBold)
        w = QFontMetricsF(f).horizontalAdvance(text) + 36
        h = 36 if at is None else 30
        if at is None:  # ortadaki bildirim tek olur; yenisi eskisinin yerini alır
            self.items = [t for t in self.items if t.anchored]
            rect = QRectF((screen_width - w) / 2, TOAST_TOP, w, h)
        else:
            rect = QRectF(at.x() - w / 2, at.y() - h / 2, w, h)
        toast = Toast(text, now, life, rect, f, at is not None)
        self.items.append(toast)
        return toast

    def prune(self, now: float) -> list[QRectF]:
        """Süresi dolanları atar; yeniden çizilmesi gereken alanları döndürür."""
        dirty = [t.dirty_rect() for t in self.items]
        self.items = [t for t in self.items if now - t.started < t.life]
        return dirty

    def paint(self, p: QPainter, now: float):
        for t in self.items:
            a = t.opacity(now)
            if a <= 0:
                continue
            path = QPainterPath()
            radius = t.rect.height() / 2
            path.addRoundedRect(t.rect, radius, radius)
            p.fillPath(path, QColor(*theme.TOAST_BG, int(235 * a)))
            p.setPen(QPen(with_alpha(theme.ACCENT, 0.7 * a), 1.2))
            p.drawPath(path)
            p.setPen(with_alpha("#FFFFFF", a))
            p.setFont(t.font)
            p.drawText(t.rect, Qt.AlignmentFlag.AlignCenter, t.text)
