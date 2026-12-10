"""Abdi Kalem – veri modeli: çizim öğeleri, sayfalar, tahtalar, oturum kaydı."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Öğeler değişmez (frozen); eq=False → kimliğe göre hash, önbellek için hızlı.


@dataclass(frozen=True, eq=False)
class Stroke:
    kind: str          # "pen" | "highlighter"
    points: tuple      # ((x, y), ...)
    color: str
    width: float

    def to_dict(self):
        return {"type": "stroke", "kind": self.kind, "color": self.color, "width": self.width,
                "points": [[round(x, 1), round(y, 1)] for x, y in self.points]}


@dataclass(frozen=True, eq=False)
class Shape:
    kind: str          # "line" | "arrow" | "rect" | "ellipse" | "polygon"
    points: tuple
    color: str
    width: float
    fill: bool = False

    def to_dict(self):
        return {"type": "shape", "kind": self.kind, "color": self.color, "width": self.width,
                "fill": self.fill, "points": [[round(x, 1), round(y, 1)] for x, y in self.points]}


@dataclass(frozen=True, eq=False)
class Text:
    pos: tuple
    text: str
    color: str
    size: float

    def to_dict(self):
        return {"type": "text", "pos": list(self.pos), "text": self.text, "color": self.color, "size": self.size}


def item_from_dict(d):
    t = d.get("type")
    if t == "stroke":
        return Stroke(d["kind"], tuple(tuple(p) for p in d["points"]), d["color"], float(d["width"]))
    if t == "shape":
        return Shape(d["kind"], tuple(tuple(p) for p in d["points"]), d["color"], float(d["width"]),
                     bool(d.get("fill", False)))
    if t == "text":
        return Text(tuple(d["pos"]), d["text"], d["color"], float(d["size"]))
    raise ValueError(f"bilinmeyen öğe: {t}")


BOARDS = ("seffaf", "beyaz", "kara", "kareli", "cizgili")
BOARD_NAMES = {
    "seffaf": "Şeffaf",
    "beyaz": "Beyaz tahta",
    "kara": "Kara tahta",
    "kareli": "Kareli",
    "cizgili": "Çizgili",
}


class Page:
    MAX_UNDO = 300

    def __init__(self, items=()):
        self.items = list(items)
        self.undo: list[list] = []
        self.redo: list[list] = []
        self._edit_base = None

    def _push_undo(self, items):
        self.undo.append(items)
        del self.undo[:-self.MAX_UNDO]
        self.redo.clear()

    def commit(self, new_items):
        self._push_undo(self.items)
        self.items = list(new_items)

    def add(self, item):
        self.commit(self.items + [item])

    def clear(self) -> bool:
        if not self.items:
            return False
        self.commit([])
        return True

    # Silgi gibi sürekli değişiklikler tek adımda geri alınsın diye:
    def begin_edit(self):
        self._edit_base = list(self.items)

    def end_edit(self) -> bool:
        base, self._edit_base = self._edit_base, None
        if base is None:
            return False
        if len(base) != len(self.items) or any(a is not b for a, b in zip(base, self.items)):
            self._push_undo(base)
            return True
        return False

    def do_undo(self) -> bool:
        if not self.undo:
            return False
        self.redo.append(self.items)
        self.items = self.undo.pop()
        return True

    def do_redo(self) -> bool:
        if not self.redo:
            return False
        self.undo.append(self.items)
        self.items = self.redo.pop()
        return True


class Document:
    def __init__(self):
        self.pages: dict[str, list[Page]] = {b: [Page()] for b in BOARDS}
        self.index: dict[str, int] = {b: 0 for b in BOARDS}
        self.board = "seffaf"
        self.dirty = False

    @property
    def page(self) -> Page:
        return self.pages[self.board][self.index[self.board]]

    def page_info(self) -> tuple[int, int]:
        return self.index[self.board] + 1, len(self.pages[self.board])

    def go_page(self, delta: int) -> bool:
        i = self.index[self.board] + delta
        if 0 <= i < len(self.pages[self.board]):
            self.index[self.board] = i
            return True
        return False

    def new_page(self):
        i = self.index[self.board] + 1
        self.pages[self.board].insert(i, Page())
        self.index[self.board] = i
        self.dirty = True

    def delete_page(self) -> bool:
        pages = self.pages[self.board]
        if len(pages) <= 1:
            return False
        del pages[self.index[self.board]]
        self.index[self.board] = min(self.index[self.board], len(pages) - 1)
        self.dirty = True
        return True

    # ------------------------------------------------------------ kayıt
    def to_dict(self):
        return {
            "version": 1,
            "board": self.board,
            "index": self.index,
            "boards": {b: [[it.to_dict() for it in p.items] for p in pages] for b, pages in self.pages.items()},
        }

    @classmethod
    def from_dict(cls, d):
        doc = cls()
        for b, pages in d.get("boards", {}).items():
            if b in BOARDS and pages:
                doc.pages[b] = [Page(item_from_dict(it) for it in items) for items in pages]
        for b, i in d.get("index", {}).items():
            if b in BOARDS:
                doc.index[b] = max(0, min(int(i), len(doc.pages[b]) - 1))
        if d.get("board") in BOARDS:
            doc.board = d["board"]
        return doc

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".oturum-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
        self.dirty = False

    @classmethod
    def load(cls, path: Path) -> "Document":
        try:
            with open(path, encoding="utf-8") as f:
                return cls.from_dict(json.load(f))
        except FileNotFoundError:
            return cls()
        except Exception:  # bozuk dosya → yedekle, temiz başla
            try:
                os.replace(path, path.with_suffix(".bozuk.json"))
            except OSError:
                pass
            return cls()
