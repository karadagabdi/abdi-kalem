"""Abdi Kalem – Qt'siz geometri yardımcıları (test edilebilir saf fonksiyonlar)."""
from __future__ import annotations

import math

Point = tuple[float, float]


def dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def seg_dist(p: Point, a: Point, b: Point) -> float:
    """``p`` noktasının ``a``–``b`` doğru parçasına uzaklığı."""
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def lerp(a: Point, b: Point, t: float) -> Point:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _segment_in_circle(a: Point, b: Point, center: Point, radius: float) -> tuple[float, float] | None:
    """``a``–``b`` parçasının daire içinde kalan kısmı, [t0, t1] olarak (yoksa None)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    fx, fy = a[0] - center[0], a[1] - center[1]
    qa = dx * dx + dy * dy
    qc = fx * fx + fy * fy - radius * radius
    if qa == 0:
        return (0.0, 1.0) if qc <= 0 else None
    qb = 2 * (fx * dx + fy * dy)
    disc = qb * qb - 4 * qa * qc
    if disc < 0:
        return None
    root = math.sqrt(disc)
    t0, t1 = (-qb - root) / (2 * qa), (-qb + root) / (2 * qa)
    if t1 < 0 or t0 > 1:
        return None
    return max(0.0, t0), min(1.0, t1)


MIN_PIECE = 0.5  # bundan kısa kalan parçalar atılır (px)


def cut_polyline(points, center: Point, radius: float) -> list[list[Point]] | None:
    """Çizgiden daireye giren kısmı keser.

    Çizgiye dokunulmadıysa ``None``; dokunulduysa kalan parçaların listesi
    (boş liste = çizginin tamamı silindi). Kesim noktaları daire sınırına denk
    gelir, böylece seyrek noktalı çizgilerde gereğinden fazlası silinmez.
    """
    pts = [tuple(p) for p in points]
    if len(pts) == 1:
        return [] if dist(pts[0], center) <= radius else None
    parts: list[list[Point]] = []
    cur: list[Point] = [pts[0]]
    touched = False
    for a, b in zip(pts, pts[1:]):
        hit = _segment_in_circle(a, b, center, radius)
        if hit is None:
            if not cur:
                cur = [a]
            cur.append(b)
            continue
        touched = True
        t0, t1 = hit
        if cur and t0 > 0:
            cur.append(lerp(a, b, t0))
        if len(cur) >= 2:
            parts.append(cur)
        cur = [lerp(a, b, t1), b] if t1 < 1 else []
    if len(cur) >= 2:
        parts.append(cur)
    if not touched:
        return None
    return [p for p in parts if sum(dist(p[i], p[i + 1]) for i in range(len(p) - 1)) >= MIN_PIECE]
