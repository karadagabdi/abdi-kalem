"""Abdi Kalem – çizim öğelerini QPainter ile çizme, sınırlar, silgi isabeti."""
from __future__ import annotations

import math
import weakref

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath,
                         QPainterPathStroker, QPen, QPolygonF)

from .model import Shape, Stroke, Text

HIGHLIGHT_ALPHA = 0.38
FILL_ALPHA = 0.28
TEXT_FLAGS = (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop).value

_paths: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()
_bounds: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


# ------------------------------------------------------------------ yollar
def smooth_path(points) -> QPainterPath:
    """Noktaların orta noktalarından geçen ikinci derece eğri – yumuşak çizgi."""
    path = QPainterPath()
    if not points:
        return path
    path.moveTo(QPointF(*points[0]))
    if len(points) < 3:
        for p in points[1:]:
            path.lineTo(QPointF(*p))
        return path
    for i in range(1, len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        path.quadTo(QPointF(x0, y0), QPointF((x0 + x1) / 2, (y0 + y1) / 2))
    path.lineTo(QPointF(*points[-1]))
    return path


def shape_path(kind: str, points) -> QPainterPath:
    path = QPainterPath()
    if kind in ("line", "arrow"):
        (x1, y1), (x2, y2) = points[0], points[-1]
        path.moveTo(x1, y1)
        path.lineTo(x2, y2)
    elif kind == "rect":
        path.addRect(QRectF(QPointF(*points[0]), QPointF(*points[1])).normalized())
    elif kind == "ellipse":
        path.addEllipse(QRectF(QPointF(*points[0]), QPointF(*points[1])).normalized())
    elif kind == "polygon":
        path.addPolygon(QPolygonF([QPointF(*p) for p in points]))
        path.closeSubpath()
    return path


def arrow_head(points, width: float) -> QPolygonF:
    (x1, y1), (x2, y2) = points[0], points[-1]
    ang = math.atan2(y2 - y1, x2 - x1)
    size = max(14.0, width * 3.4)
    spread = math.radians(26)
    a = QPointF(x2 - size * math.cos(ang - spread), y2 - size * math.sin(ang - spread))
    b = QPointF(x2 - size * math.cos(ang + spread), y2 - size * math.sin(ang + spread))
    return QPolygonF([QPointF(x2, y2), a, b])


def item_path(item) -> QPainterPath:
    p = _paths.get(item)
    if p is None:
        if isinstance(item, Stroke):
            p = smooth_path(item.points)
        elif isinstance(item, Shape):
            p = shape_path(item.kind, item.points)
        else:
            p = QPainterPath()
        _paths[item] = p
    return p


def text_font(size: float) -> QFont:
    f = QFont()
    f.setPixelSize(max(6, int(round(size))))
    f.setWeight(QFont.Weight.Medium)
    return f


def text_rect(item: Text) -> QRectF:
    fm = QFontMetricsF(text_font(item.size))
    return fm.boundingRect(QRectF(item.pos[0], item.pos[1], 1e5, 1e5), TEXT_FLAGS, item.text)


def item_bounds(item) -> QRectF:
    b = _bounds.get(item)
    if b is None:
        if isinstance(item, Text):
            b = text_rect(item).adjusted(-4, -4, 4, 4)
        else:
            m = item.width / 2 + 3
            if isinstance(item, Shape) and item.kind == "arrow":
                m += item.width * 3.4 + 14
            b = item_path(item).boundingRect().adjusted(-m, -m, m, m)
        _bounds[item] = b
    return b


def points_bounds(points, width: float) -> QRectF:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    m = width / 2 + 4
    return QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)


# ------------------------------------------------------------------- çizim
def _color(hexcolor: str, alpha: float) -> QColor:
    c = QColor(hexcolor)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


def draw_points(p: QPainter, points, color: str, width: float, kind: str, opacity: float = 1.0, path=None):
    alpha = (HIGHLIGHT_ALPHA if kind == "highlighter" else 1.0) * opacity
    c = _color(color, alpha)
    if len(points) == 1:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(*points[0]), width / 2, width / 2)
        return
    cap = Qt.PenCapStyle.SquareCap if kind == "highlighter" else Qt.PenCapStyle.RoundCap
    p.setPen(QPen(c, width, Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path if path is not None else smooth_path(points))


def draw_item(p: QPainter, item, opacity: float = 1.0):
    if isinstance(item, Stroke):
        draw_points(p, item.points, item.color, item.width, item.kind, opacity, item_path(item))
    elif isinstance(item, Shape):
        c = _color(item.color, opacity)
        p.setPen(QPen(c, item.width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if item.fill and item.kind not in ("line", "arrow"):
            p.setBrush(_color(item.color, FILL_ALPHA * opacity))
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(item_path(item))
        if item.kind == "arrow":
            p.setBrush(c)
            p.setPen(QPen(c, max(1.0, item.width * 0.6), Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolygon(arrow_head(item.points, item.width))
    elif isinstance(item, Text):
        p.setFont(text_font(item.size))
        p.setPen(_color(item.color, opacity))
        p.drawText(QRectF(item.pos[0], item.pos[1], 1e5, 1e5), TEXT_FLAGS, item.text)


# ------------------------------------------------------------------- silgi
def _seg_dist(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def item_hit(item, x: float, y: float, r: float) -> bool:
    if isinstance(item, Stroke):
        lim = r + item.width / 2
        pts = item.points
        if len(pts) == 1:
            return math.hypot(pts[0][0] - x, pts[0][1] - y) <= lim
        return any(_seg_dist(x, y, *pts[i], *pts[i + 1]) <= lim for i in range(len(pts) - 1))
    if isinstance(item, Shape):
        path = item_path(item)
        st = QPainterPathStroker()
        st.setWidth(item.width + 2 * r)
        pt = QPointF(x, y)
        if st.createStroke(path).contains(pt):
            return True
        if item.fill and path.contains(pt):
            return True
        return item.kind == "arrow" and arrow_head(item.points, item.width).containsPoint(
            pt, Qt.FillRule.OddEvenFill)
    if isinstance(item, Text):
        return text_rect(item).adjusted(-r, -r, r, r).contains(QPointF(x, y))
    return False


def erase_stroke(item: Stroke, x: float, y: float, r: float):
    """Kalem çizgisinin silgi dairesine giren kısmını keser.

    Değişiklik yoksa None, varsa kalan parçaların listesini döndürür.
    """
    lim = r + item.width / 2
    pts = item.points
    inside = [math.hypot(px - x, py - y) <= lim for px, py in pts]
    cut_after = [False] * len(pts)  # i ile i+1 arası kesilsin mi
    for i in range(len(pts) - 1):
        if not inside[i] and not inside[i + 1] and _seg_dist(x, y, *pts[i], *pts[i + 1]) <= lim:
            cut_after[i] = True
    if not any(inside) and not any(cut_after):
        return None
    parts, cur = [], []
    for i, p in enumerate(pts):
        if inside[i]:
            if len(cur) >= 2:
                parts.append(cur)
            cur = []
            continue
        cur.append(p)
        if cut_after[i]:
            if len(cur) >= 2:
                parts.append(cur)
            cur = []
    if len(cur) >= 2:
        parts.append(cur)
    return [Stroke(item.kind, tuple(seg), item.color, item.width) for seg in parts]


# -------------------------------------------------------------- tahtalar
BOARD_COLORS = {
    "beyaz": "#FBFBF8",
    "kara": "#1F2B25",
    "kareli": "#FBFBF8",
    "cizgili": "#FBFBF8",
}
DARK_BOARDS = {"kara"}


def draw_board(p: QPainter, board: str, rect: QRectF, clip: QRectF | None = None):
    if board == "seffaf":
        return
    p.fillRect(clip or rect, QColor(BOARD_COLORS[board]))
    if board == "kara":
        g = QColor(255, 255, 255, 10)
        p.setPen(QPen(g, 1))
        p.drawRect(rect.adjusted(14, 14, -14, -14))
    elif board == "kareli":
        step = 40
        minor = QPen(QColor("#DCE7F3"), 1)
        major = QPen(QColor("#BFD2EA"), 1.2)
        x = 0
        while x < rect.width():
            p.setPen(major if x % (step * 5) == 0 else minor)
            p.drawLine(QPointF(x + 0.5, 0), QPointF(x + 0.5, rect.height()))
            x += step
        y = 0
        while y < rect.height():
            p.setPen(major if y % (step * 5) == 0 else minor)
            p.drawLine(QPointF(0, y + 0.5), QPointF(rect.width(), y + 0.5))
            y += step
    elif board == "cizgili":
        p.setPen(QPen(QColor("#D3E0F0"), 1.2))
        y = 96
        while y < rect.height():
            p.drawLine(QPointF(0, y), QPointF(rect.width(), y))
            y += 44
        p.setPen(QPen(QColor("#F0B4B4"), 1.5))
        p.drawLine(QPointF(110, 0), QPointF(110, rect.height()))
