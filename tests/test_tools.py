"""Araç tablosu tutarlılığı: her aracın simgesi, kısayolu ve kalınlık ayarı olmalı."""
import unittest

from abdi_kalem import tools
from abdi_kalem.geometry import shape_points
from abdi_kalem.settings import DEFAULTS, WIDTH_RANGES


class ToolTableTest(unittest.TestCase):
    def test_keys_unique(self):
        keys = [t.key for t in tools.TOOLS]
        self.assertEqual(len(keys), len(set(keys)))

    def test_width_keys_have_ranges_and_defaults(self):
        for t in tools.TOOLS:
            if t.width_key:
                with self.subTest(tool=t.id):
                    self.assertIn(t.width_key, WIDTH_RANGES)
                    self.assertIn(t.width_key, DEFAULTS["widths"])

    def test_icons_exist(self):
        from abdi_kalem.icons import PATHS
        for t in tools.TOOLS:
            with self.subTest(tool=t.id):
                self.assertIn(t.icon, PATHS)

    def test_turkish_letter_keys(self):
        self.assertEqual(tools.TOOL_KEY_CODES[0xC7], "line")       # Ç
        self.assertEqual(tools.TOOL_KEY_CODES[0xDC], "triangle")   # Ü
        self.assertEqual(tools.TOOL_KEY_CODES[ord("P")], "pen")

    def test_help_lists_every_tool_key(self):
        from abdi_kalem.panels import help_html
        html = help_html()
        for t in tools.TOOLS:
            with self.subTest(tool=t.id):
                self.assertIn(f"<b>{t.key}</b>", html)


class ShapePointsTest(unittest.TestCase):
    def test_shift_makes_square(self):
        kind, pts = shape_points("rect", (0, 0), (100, 40), constrain=True)
        self.assertEqual((kind, pts[1]), ("rect", (100, 100)))

    def test_shift_snaps_line_to_45_degrees(self):
        _, (_, end) = shape_points("line", (0, 0), (100, 90), constrain=True)
        self.assertAlmostEqual(end[0], end[1])

    def test_triangle_apex_follows_drag_direction(self):
        _, down = shape_points("triangle", (0, 0), (100, 80), constrain=False)
        _, up = shape_points("triangle", (0, 80), (100, 0), constrain=False)
        self.assertEqual(down[0][1], 0)
        self.assertEqual(up[0][1], 80)


if __name__ == "__main__":
    unittest.main()
