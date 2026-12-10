"""Akıllı kalem şekil tanıma: titrek elle çizilmiş şekiller doğru tanınmalı."""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from abdi_kalem.recognize import recognize  # noqa: E402


def wobble(pts, amp, rnd):
    """El titremesi: düşük frekanslı sapma + küçük gürültü."""
    out = []
    phase = rnd.uniform(0, 6.28)
    for i, (x, y) in enumerate(pts):
        s = math.sin(i * 0.09 + phase) * amp
        out.append((x + s + rnd.gauss(0, amp * 0.25), y - s * 0.7 + rnd.gauss(0, amp * 0.25)))
    return out


def polyline(vertices, step=4.0, close=True, round_r=0.0, start_frac=0.0, overshoot=0.0):
    vs = list(vertices) + ([vertices[0]] if close else [])
    segs = []
    for i in range(len(vs) - 1):
        a, b = vs[i], vs[i + 1]
        n = max(2, int(math.dist(a, b) / step))
        segs += [(a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n) for t in range(n)]
    if close:
        k = int(len(segs) * start_frac)
        segs = segs[k:] + segs[:k]
        segs += segs[: int(len(segs) * overshoot)]
    else:
        segs.append(vs[-1])
    if round_r:  # köşeleri yuvarla (hareketli ortalama)
        w = int(round_r / step)
        n = len(segs)
        segs = [(sum(segs[(i + j) % n][0] for j in range(-w, w + 1)) / (2 * w + 1),
                 sum(segs[(i + j) % n][1] for j in range(-w, w + 1)) / (2 * w + 1)) for i in range(n)]
    return segs


def ellipse(cx, cy, rx, ry, n=120, start=0.0, gap=0.04):
    return [(cx + rx * math.cos(start + t * (2 * math.pi) * (1 - gap) / n),
             cy + ry * math.sin(start + t * (2 * math.pi) * (1 - gap) / n)) for t in range(n)]


def rot(pts, ang, c):
    s, co = math.sin(ang), math.cos(ang)
    return [(c[0] + (x - c[0]) * co - (y - c[1]) * s, c[1] + (x - c[0]) * s + (y - c[1]) * co) for x, y in pts]


def run_cases():
    rnd = random.Random(7)
    cases = []
    for k in range(12):
        s = rnd.uniform(80, 400)
        x, y = rnd.uniform(50, 500), rnd.uniform(50, 400)
        sq = [(x, y), (x + s, y), (x + s, y + s * rnd.uniform(0.9, 1.1)), (x, y + s)]
        cases.append(("Kare", wobble(polyline(sq, round_r=s * 0.06, start_frac=rnd.random(),
                                              overshoot=rnd.uniform(0, 0.05)), s * 0.015, rnd)))
        r = [(x, y), (x + s * 1.8, y), (x + s * 1.8, y + s), (x, y + s)]
        cases.append(("Dikdörtgen", wobble(polyline(r, round_r=s * 0.05, start_frac=rnd.random()), s * 0.015, rnd)))
        c = (x + s / 2, y + s / 2)
        cases.append(("Kare~eğik", wobble(rot(polyline(sq, start_frac=rnd.random()), math.radians(25), c), s * 0.012, rnd)))
        cases.append(("Daire", wobble(ellipse(c[0], c[1], s / 2, s / 2 * rnd.uniform(0.93, 1.07),
                                              start=rnd.uniform(0, 6)), s * 0.015, rnd)))
        cases.append(("Elips", wobble(ellipse(c[0], c[1], s, s / 2, start=rnd.uniform(0, 6)), s * 0.015, rnd)))
        tri = [(x + s / 2, y), (x + s, y + s * 0.9), (x, y + s * 0.88)]
        cases.append(("Üçgen", wobble(polyline(tri, round_r=s * 0.04, start_frac=rnd.random()), s * 0.012, rnd)))
        ln = polyline([(x, y), (x + s * 1.5, y + s * rnd.uniform(-0.6, 0.6))], close=False)
        cases.append(("Çizgi", wobble(ln, 1.5, rnd)))
        scribble = [(x + i * 3 + 40 * math.sin(i * 0.5), y + 60 * math.sin(i * 0.23)) for i in range(120)]
        cases.append((None, scribble))
        u = polyline([(x, y), (x, y + s), (x + s, y + s), (x + s, y)], close=False)
        cases.append((None, wobble(u, 2, rnd)))
        star = [(c[0] + s / 2 * math.cos(math.pi / 2 + i * 4 * math.pi / 5),
                 c[1] - s / 2 * math.sin(math.pi / 2 + i * 4 * math.pi / 5)) for i in range(5)]
        cases.append((None, polyline(star)))

    fails = 0
    tally = {}
    for want, pts in cases:
        res = recognize(pts)
        got = res["label"] if res else None
        key = want.replace("~eğik", "") if want else None
        ok = got == key or (want == "Kare~eğik" and got in ("Kare", "Dikdörtgen") and res["kind"] == "polygon")
        tally.setdefault(want, [0, 0])
        tally[want][0] += ok
        tally[want][1] += 1
        if not ok:
            fails += 1
    return fails, len(cases), tally


class RecognizeTest(unittest.TestCase):
    def test_noisy_hand_drawn_shapes(self):
        fails, total, tally = run_cases()
        self.assertLessEqual(fails, total * 0.04, tally)


if __name__ == "__main__":
    fails, total, tally = run_cases()
    for want, (ok, n) in tally.items():
        print(f"{str(want):12s} {ok}/{n}")
    print("hata:", fails, "/", total)
    sys.exit(0 if fails <= total * 0.04 else 1)
