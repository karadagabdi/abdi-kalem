"""Veri modeli: sayfa geri alma, kayıt/yükleme ve bozuk dosyaya dayanıklılık."""
import json
import tempfile
import unittest
from pathlib import Path

from abdi_kalem.model import Document, Page, Shape, Stroke, Text, item_from_dict


def stroke(n=0):
    return Stroke("pen", ((0, 0), (10, n)), "#E53935", 4.0)


class PageTest(unittest.TestCase):
    def test_add_undo_redo(self):
        page = Page()
        a, b = stroke(1), stroke(2)
        page.add(a)
        page.add(b)
        self.assertEqual(page.items, [a, b])
        self.assertTrue(page.do_undo())
        self.assertEqual(page.items, [a])
        self.assertTrue(page.do_redo())
        self.assertEqual(page.items, [a, b])
        self.assertFalse(page.do_redo())

    def test_new_change_clears_redo(self):
        page = Page([stroke()])
        page.add(stroke(1))
        page.do_undo()
        page.add(stroke(2))
        self.assertFalse(page.redo)

    def test_edit_session_is_one_undo_step(self):
        a, b = stroke(1), stroke(2)
        page = Page([a, b])
        page.begin_edit()
        page.items = [b]
        page.items = []
        self.assertTrue(page.end_edit())
        self.assertEqual(page.items, [])
        page.do_undo()
        self.assertEqual(page.items, [a, b])

    def test_edit_without_change_adds_no_undo(self):
        page = Page([stroke()])
        page.begin_edit()
        self.assertFalse(page.end_edit())
        self.assertFalse(page.undo)

    def test_undo_limit(self):
        page = Page()
        for i in range(Page.MAX_UNDO + 20):
            page.add(stroke(i))
        self.assertEqual(len(page.undo), Page.MAX_UNDO)

    def test_clear_empty_page_is_noop(self):
        self.assertFalse(Page().clear())


class DocumentTest(unittest.TestCase):
    def test_pages(self):
        doc = Document()
        doc.new_page()
        self.assertEqual(doc.page_info(), (2, 2))
        self.assertTrue(doc.go_page(-1))
        self.assertFalse(doc.go_page(-1))
        self.assertTrue(doc.delete_page())
        self.assertFalse(doc.delete_page())  # son sayfa silinmez

    def test_round_trip(self):
        doc = Document()
        doc.page.add(stroke(3))
        doc.page.add(Shape("arrow", ((1, 2), (3, 4)), "#000000", 2.0, False))
        doc.page.add(Text((5, 6), "Merhaba\nDünya", "#FFFFFF", 30.0))
        doc.board = "kara"
        doc.page.add(Shape("polygon", ((0, 0), (5, 0), (0, 5)), "#43A047", 3.0, True))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "oturum.json"
            doc.save(path)
            loaded = Document.load(path)
        self.assertEqual(loaded.board, "kara")
        self.assertEqual(len(loaded.pages["seffaf"][0].items), 3)
        self.assertEqual(loaded.pages["kara"][0].items[0].kind, "polygon")
        self.assertEqual(loaded.pages["seffaf"][0].items[2].text, "Merhaba\nDünya")

    def test_save_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as d:
            Document().save(Path(d) / "oturum.json")
            self.assertEqual([p.name for p in Path(d).iterdir()], ["oturum.json"])


class BrokenFileTest(unittest.TestCase):
    def load(self, content: str):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = Path(d.name) / "oturum.json"
        path.write_text(content, encoding="utf-8")
        return Document.load(path), Path(d.name)

    def test_invalid_json_is_backed_up(self):
        doc, folder = self.load("{bozuk")
        self.assertEqual(doc.page.items, [])
        self.assertTrue(any("bozuk" in p.name for p in folder.iterdir()))

    def test_wrong_top_level_type(self):
        doc, _ = self.load("[]")
        self.assertEqual(doc.page.items, [])

    def test_bad_items_are_skipped_good_kept(self):
        good = {"type": "stroke", "kind": "pen", "points": [[0, 0], [5, 5]], "color": "#E53935", "width": 4}
        bad = [
            {"type": "stroke", "kind": "pen", "points": [[1, 2, 3]], "color": "#E53935", "width": 4},
            {"type": "stroke", "kind": "pen", "points": [[0, 0]], "color": "kırmızı", "width": 4},
            {"type": "shape", "kind": "rect", "points": [[0, 0]], "color": "#000000", "width": 2},
            {"type": "shape", "kind": "polygon", "points": [[0, 0], [1, 1]], "color": "#000000", "width": 2},
            {"type": "text", "pos": [0, 0], "text": None, "color": "#000000", "size": 20},
            {"type": "stroke", "kind": "pen", "points": [[0, "x"]], "color": "#000000", "width": 4},
            {"type": "stroke", "kind": "pen", "points": [[0, 0]], "color": "#000000", "width": float("nan")},
            {"type": "bilinmeyen"},
            "metin",
        ]
        data = {"boards": {"seffaf": [[good] + bad]}, "index": {"seffaf": "x"}, "board": "yok"}
        doc, folder = self.load(json.dumps(data))
        self.assertEqual(len(doc.page.items), 1)
        self.assertEqual(doc.board, "seffaf")
        self.assertTrue(any("bozuk" in p.name for p in folder.iterdir()))  # kısmen bozuk → kopya

    def test_item_from_dict_rejects_three_component_point(self):
        with self.assertRaises(ValueError):
            item_from_dict({"type": "stroke", "kind": "pen", "points": [[1, 2, 3]], "color": "#000000",
                            "width": 3})


if __name__ == "__main__":
    unittest.main()
