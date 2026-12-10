"""Abdi Kalem – elle çizilen şekli tanıma (akıllı kalem).

Qt kullanmaz; saf Python. ``recognize(points)`` elle çizilmiş bir çizginin
noktalarını alır ve düzgün bir şekle benziyorsa onu döndürür:

    {"kind": "line" | "rect" | "ellipse" | "polygon",
     "points": [...], "label": "Kare" | "Dikdörtgen" | ...}

Benzemiyorsa ``None`` döner ve çizim olduğu gibi kalır.
"""
from __future__ import annotations

import math

from .geometry import Point, dist, seg_dist

# Eşikler: titrek elle çizilmiş 120 örnekle ayarlandı (tests/test_recognize.py).
MIN_POINT_GAP = 0.5          # bundan yakın ardışık noktalar tek sayılır (px)
MIN_DIAGONAL = 14            # bundan küçük çizimler tanınmaz (px)
LINE_MIN_LENGTH = 20         # düz çizgi için en kısa uç-uç uzaklık (px)
LINE_MAX_DEVIATION = 0.07    # düz çizgiden en çok sapma (uzunluğa oran)
LINE_MIN_TOLERANCE = 5.0     # kısa çizgilerde sapma toleransı en az bu kadar (px)
LINE_MAX_WIGGLE = 1.25       # yol uzunluğu / uç-uç uzaklık sınırı
CLOSE_GAP = 0.22             # uçlar arası boşluk / köşegen → "kapalı" sayılır
CLOSE_GAP_MIN = 15           # küçük şekillerde kapalılık toleransı en az bu kadar (px)
CLOSED_MIN_PERIMETER = 1.8   # kapalı şeklin çevresi / köşegen
RING_SAMPLES = 64            # kapalı şekil bu kadar eşit noktaya bölünür
CORNER_EPS = 0.035           # köşe bulma (RDP) hassasiyeti: çevreye oran
CORNER_MAX_ANGLE = 145       # bundan geniş açılı köşe "düz" sayılır (derece)
CORNER_MERGE = 0.12          # bundan yakın köşeler birleşir (köşegene oran)
CORNERED_MIN = 0.42          # dönüşün köşelerde toplanma oranı (kare ≈ 0.8, daire ≈ 0.2)
POLY_MAX_ERR = 0.06          # köşeli şekle uyum hatası (köşegene oran)
POLY_STRICT_ERR = 0.045      # köşesi belirsiz şekil için daha sıkı uyum
ELLIPSE_MAX_ERR = 0.13       # elipse uyum hatası (yarıçapa oran)
SQUARE_RATIO = 0.82          # kısa/uzun kenar bundan büyükse kare
CIRCLE_RATIO = 0.85          # kısa/uzun eksen bundan büyükse daire
AXIS_SNAP_DEG = 12           # dikdörtgen bu açıdan azsa eğikliği sıfırlanır
LINE_SNAP_DEG = 7            # çizgi 45°'nin katlarına bu kadar yakınsa düzeltilir
BASE_SNAP_DEG = 10           # üçgen tabanı yataya bu kadar yakınsa düzeltilir


def path_length(pts) -> float:
    return sum(dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def resample(pts, n: int) -> list[Point]:
    """Yolu ``n`` adet eşit aralıklı noktaya böler."""
    total = path_length(pts)
    if total == 0 or len(pts) < 2:
        return [pts[0]] * n
    step = total / (n - 1)
    out = [pts[0]]
    acc = 0.0
    prev = pts[0]
    i = 1
    while i < len(pts) and len(out) < n:
        cur = pts[i]
        d = dist(prev, cur)
        if d > 0 and acc + d >= step:
            t = (step - acc) / d
            q = (prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1]))
            out.append(q)
            prev = q
            acc = 0.0
        else:
            acc += d
            prev = cur
            i += 1
    while len(out) < n:
        out.append(pts[-1])
    return out


def _rdp(pts, eps: float, lo: int, hi: int, out: list[int]) -> None:
    dmax, idx = -1.0, -1
    for i in range(lo + 1, hi):
        d = seg_dist(pts[i], pts[lo], pts[hi])
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        _rdp(pts, eps, lo, idx, out)
        out.append(idx)
        _rdp(pts, eps, idx, hi, out)


def _interior_angle(prev: Point, v: Point, nxt: Point) -> float:
    a = (prev[0] - v[0], prev[1] - v[1])
    b = (nxt[0] - v[0], nxt[1] - v[1])
    na, nb = math.hypot(*a), math.hypot(*b)
    if na == 0 or nb == 0:
        return 180.0
    c = max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / (na * nb)))
    return math.degrees(math.acos(c))


def _corner_concentration(ring: list[Point], k: int = 2) -> float:
    """Toplam dönüşün ne kadarı birkaç noktada toplanıyor?

    Kare/üçgende dönüş köşelerde yoğunlaşır (değer yüksek), dairede
    her yere eşit yayılır (değer düşük).
    """
    n = len(ring)
    turns = []
    for i in range(n):
        a, b, c = ring[(i - k) % n], ring[i], ring[(i + k) % n]
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        turns.append(abs(math.atan2(v1[0] * v2[1] - v1[1] * v2[0],
                                    v1[0] * v2[0] + v1[1] * v2[1])))
    total = sum(turns) or 1.0
    top = sorted(turns, reverse=True)[: max(1, n // 5)]
    return sum(top) / total


def _corners(ring: list[Point], perimeter: float, diag: float) -> list[Point]:
    """Kapalı yolun köşelerini bulur (Ramer–Douglas–Peucker + temizlik)."""
    n = len(ring)
    far = max(range(n), key=lambda i: dist(ring[0], ring[i]))
    if far == 0:
        return []
    eps = CORNER_EPS * perimeter
    seq1 = ring[: far + 1]
    seq2 = ring[far:] + [ring[0]]
    i1: list[int] = []
    i2: list[int] = []
    _rdp(seq1, eps, 0, len(seq1) - 1, i1)
    _rdp(seq2, eps, 0, len(seq2) - 1, i2)
    verts = [ring[0]] + [seq1[i] for i in sorted(i1)] + [ring[far]] + [seq2[i] for i in sorted(i2)]

    changed = True
    while changed and len(verts) > 3:
        changed = False
        m = len(verts)
        # Neredeyse düz (≈180°) köşeleri at – en düz olanı önce.
        angles = [_interior_angle(verts[i - 1], verts[i], verts[(i + 1) % m]) for i in range(m)]
        j = max(range(m), key=lambda i: angles[i])
        if angles[j] > CORNER_MAX_ANGLE:
            del verts[j]
            changed = True
            continue
        # Birbirine çok yakın köşeleri birleştir.
        for i in range(m):
            a, b = verts[i], verts[(i + 1) % m]
            if dist(a, b) < CORNER_MERGE * diag:
                verts[i] = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                del verts[(i + 1) % m]
                changed = True
                break
    return verts


def _poly_err(ring: list[Point], poly: list[Point]) -> float:
    m = len(poly)
    return sum(min(seg_dist(p, poly[i], poly[(i + 1) % m]) for i in range(m)) for p in ring) / len(ring)


def _ellipse_err(ring: list[Point], cx: float, cy: float, rx: float, ry: float) -> float:
    rx, ry = max(rx, 1e-6), max(ry, 1e-6)
    return sum(abs(math.hypot((x - cx) / rx, (y - cy) / ry) - 1.0) for x, y in ring) / len(ring)


def _rotate(p: Point, c: Point, ang: float) -> Point:
    s, co = math.sin(ang), math.cos(ang)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * co - y * s, c[1] + x * s + y * co)


# ------------------------------------------------------------ şekil kurucular
def _snap_line(a: Point, b: Point) -> list[Point]:
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    step = math.pi / 4
    snapped = round(ang / step) * step
    if abs(ang - snapped) < math.radians(LINE_SNAP_DEG):
        length = dist(a, b)
        b = (a[0] + length * math.cos(snapped), a[1] + length * math.sin(snapped))
    return [a, b]


def _rect_from(poly: list[Point]) -> dict:
    angs = []
    for i in range(4):
        a, b = poly[i], poly[(i + 1) % 4]
        angs.append(math.atan2(b[1] - a[1], b[0] - a[0]))
    # Kenar yönlerinin 90°'lik ortalaması (4θ hilesi).
    phi = math.atan2(sum(math.sin(4 * t) for t in angs), sum(math.cos(4 * t) for t in angs)) / 4
    if abs(phi) < math.radians(AXIS_SNAP_DEG):
        phi = 0.0
    c = (sum(p[0] for p in poly) / 4, sum(p[1] for p in poly) / 4)
    rot = [_rotate(p, c, -phi) for p in poly]
    xs = sorted(p[0] for p in rot)
    ys = sorted(p[1] for p in rot)
    # İki en soldaki / en sağdaki köşenin ortalaması – dış uçlara göre daha sağlam.
    x1, x2 = (xs[0] + xs[1]) / 2, (xs[2] + xs[3]) / 2
    y1, y2 = (ys[0] + ys[1]) / 2, (ys[2] + ys[3]) / 2
    w, h = x2 - x1, y2 - y1
    label = "Dikdörtgen"
    if min(w, h) / max(w, h, 1e-6) > SQUARE_RATIO:
        side = (w + h) / 2
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        x1, x2, y1, y2 = mx - side / 2, mx + side / 2, my - side / 2, my + side / 2
        label = "Kare"
    if phi == 0.0:
        return {"kind": "rect", "points": [(x1, y1), (x2, y2)], "label": label}
    corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    return {"kind": "polygon", "points": [_rotate(p, c, phi) for p in corners], "label": label}


def _triangle_from(poly: list[Point]) -> dict:
    pts = list(poly)
    for i in range(3):
        a, b = pts[i], pts[(i + 1) % 3]
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
        if min(ang, 180 - ang) < BASE_SNAP_DEG:  # yataya yakın taban → yatay yap
            y = (a[1] + b[1]) / 2
            pts[i] = (a[0], y)
            pts[(i + 1) % 3] = (b[0], y)
            break
    return {"kind": "polygon", "points": pts, "label": "Üçgen"}


def _ellipse_from(minx, miny, w, h) -> dict:
    cx, cy = minx + w / 2, miny + h / 2
    if min(w, h) / max(w, h, 1e-6) > CIRCLE_RATIO:
        r = (w + h) / 4
        return {"kind": "ellipse", "points": [(cx - r, cy - r), (cx + r, cy + r)], "label": "Daire"}
    return {"kind": "ellipse", "points": [(minx, miny), (minx + w, miny + h)], "label": "Elips"}


# ------------------------------------------------------------------- tanıma
def recognize(points) -> dict | None:
    pts: list[Point] = []
    for p in points:
        q = (float(p[0]), float(p[1]))
        if not pts or dist(pts[-1], q) > MIN_POINT_GAP:
            pts.append(q)
    if len(pts) < 4:
        return None

    total = path_length(pts)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    w, h = maxx - minx, maxy - miny
    diag = math.hypot(w, h)
    if diag < MIN_DIAGONAL:
        return None

    a, b = pts[0], pts[-1]
    chord = dist(a, b)

    # Düz çizgi
    if chord >= LINE_MIN_LENGTH:
        dev = max(seg_dist(p, a, b) for p in pts)
        if dev < max(LINE_MIN_TOLERANCE, LINE_MAX_DEVIATION * chord) and total < chord * LINE_MAX_WIGGLE:
            return {"kind": "line", "points": _snap_line(a, b), "label": "Çizgi"}

    closed = chord < max(CLOSE_GAP * diag, CLOSE_GAP_MIN) and total > CLOSED_MIN_PERIMETER * diag
    if not closed:
        return None

    ring = resample(pts + [pts[0]], RING_SAMPLES + 1)[:-1]
    cornered = _corner_concentration(ring)
    poly = _corners(ring, total, diag)
    poly_err = _poly_err(ring, poly) / diag if len(poly) >= 3 else 1.0
    ellipse_err = _ellipse_err(ring, minx + w / 2, miny + h / 2, w / 2, h / 2)

    def as_poly() -> dict:
        return _rect_from(poly) if len(poly) == 4 else _triangle_from(poly)

    if cornered > CORNERED_MIN and len(poly) in (3, 4) and poly_err < POLY_MAX_ERR:
        return as_poly()
    if ellipse_err < ELLIPSE_MAX_ERR:
        return _ellipse_from(minx, miny, w, h)
    if len(poly) in (3, 4) and poly_err < POLY_STRICT_ERR:
        return as_poly()
    return None
