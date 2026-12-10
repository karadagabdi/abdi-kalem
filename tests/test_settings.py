"""Ayarlar: bozuk ya da yanlış türde değerler uygulamayı çökertmemeli."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from abdi_kalem import settings
from abdi_kalem.settings import DEFAULTS, WIDTH_RANGES, Settings, sanitize


class SettingsFileTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.file = self.dir / "ayarlar.json"
        for name, value in (("CONFIG_DIR", self.dir), ("SETTINGS_FILE", self.file)):
            patcher = mock.patch.object(settings, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def load_text(self, text):
        self.file.write_text(text, encoding="utf-8")
        return Settings.load()

    def test_broken_contents_fall_back_to_defaults(self):
        for text in ("[]", "null", "{bozuk", '{"widths": {"pen": null}}', '{"widths": []}',
                     '{"toolbar_pos": [1]}', '{"toolbar_pos": ["a", "b"]}', '{"tool": 5}',
                     '{"color": "kırmızı"}', '{"fade_secs": "çok"}', '{"hide_in_pass": "evet"}'):
            with self.subTest(text=text):
                s = self.load_text(text)
                self.assertEqual(dict(s), DEFAULTS)

    def test_values_are_clamped(self):
        s = self.load_text(json.dumps({"widths": {"pen": 9999, "eraser": -5}, "spot_radius": 1,
                                       "toolbar_pos": [2, -1], "fade_secs": 100}))
        self.assertEqual(s["widths"]["pen"], WIDTH_RANGES["pen"][1])
        self.assertEqual(s["widths"]["eraser"], WIDTH_RANGES["eraser"][0])
        self.assertEqual(s["toolbar_pos"], [1.0, 0.0])
        self.assertEqual(s["fade_secs"], 15)
        self.assertEqual(s["spot_radius"], 50)

    def test_save_only_when_changed(self):
        s = Settings.load()
        self.assertTrue(s.save())
        self.assertFalse(self.file.exists())  # değişiklik yok → dosya yazılmadı
        s.set("color", "#00bfa5")
        self.assertTrue(s.save())
        self.assertEqual(json.loads(self.file.read_text())["color"], "#00BFA5")

    def test_setters_validate(self):
        s = Settings.load()
        self.assertEqual(s.set("tool", "yok"), DEFAULTS["tool"])
        self.assertEqual(s.set_width("highlighter", 1), WIDTH_RANGES["highlighter"][0])


class SanitizeTest(unittest.TestCase):
    def test_every_default_survives_sanitize(self):
        for key, value in DEFAULTS.items():
            with self.subTest(key=key):
                self.assertEqual(sanitize(key, value), value)


if __name__ == "__main__":
    unittest.main()
