"""Parça silgi geometrisi: çizgiyi silgi dairesinin kestiği yerden böler."""
import math
import unittest

from abdi_kalem.geometry import cut_polyline, seg_dist


def length(part):
    return sum(math.dist(part[i], part[i + 1]) for i in range(len(part) - 1))


class CutPolylineTest(unittest.TestCase):
    def test_miss_returns_none(self):
        self.assertIsNone(cut_polyline([(0, 0), (100, 0)], (50, 50), 10))

    def test_cut_middle_of_sparse_line(self):
        # Noktalar 100 px aralıklı; 10 px'lik silgi yalnızca 20 px silmeli.
        parts = cut_polyline([(0, 0), (100, 0), (200, 0)], (50, 0), 10)
        self.assertEqual(len(parts), 2)
        self.assertAlmostEqual(parts[0][-1][0], 40)
        self.assertAlmostEqual(parts[1][0][0], 60)
        self.assertAlmostEqual(length(parts[0]) + length(parts[1]), 180)

    def test_cut_start(self):
        parts = cut_polyline([(0, 0), (100, 0)], (0, 0), 10)
        self.assertEqual(len(parts), 1)
        self.assertAlmostEqual(parts[0][0][0], 10)

    def test_whole_line_inside(self):
        self.assertEqual(cut_polyline([(0, 0), (5, 0), (10, 0)], (5, 0), 50), [])

    def test_single_point(self):
        self.assertEqual(cut_polyline([(0, 0)], (1, 1), 5), [])
        self.assertIsNone(cut_polyline([(0, 0)], (100, 100), 5))

    def test_tiny_leftovers_dropped(self):
        parts = cut_polyline([(0, 0), (20.2, 0)], (10, 0), 10)
        self.assertEqual(parts, [])

    def test_seg_dist(self):
        self.assertAlmostEqual(seg_dist((5, 5), (0, 0), (10, 0)), 5)
        self.assertAlmostEqual(seg_dist((-3, 4), (0, 0), (10, 0)), 5)
        self.assertAlmostEqual(seg_dist((1, 1), (0, 0), (0, 0)), math.sqrt(2))


if __name__ == "__main__":
    unittest.main()
