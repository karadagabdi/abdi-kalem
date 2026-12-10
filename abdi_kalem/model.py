"""Abdi Kalem – veri modeli: çizim öğeleri, sayfalar, tahtalar, oturum kaydı."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import tempfile
import time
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


STROKE_KINDS = ("pen", "highlighter")
SHAPE_POINT_COUNTS = {"line": 2, "arrow": 2, "rect": 2, "ellipse": 2}  # polygon: en az 3
MAX_SIZE = 1000.0
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _number(v, lo: float = -1e6, hi: float = 1e6) -> float:
    x = float(v)
    if not math.isfinite(x) or not lo <= x <= hi:
        raise ValueError(f"geçersiz sayı: {v!r}")
    return x


def _point(p) -> tuple[float, float]:
    if not isinstance(p, (list, tuple)) or len(p) != 2:
        raise ValueError(f"geçersiz nokta: {p!r}")
    return _number(p[0]), _number(p[1])


def _points(ps, min_count: int) -> tuple:
    if not isinstance(ps, list) or len(ps) < min_count:
        raise ValueError("geçersiz nokta listesi")
    return tuple(_point(p) for p in ps)


def _color(c) -> str:
    if not isinstance(c, str) or not _HEX_COLOR.match(c):
        raise ValueError(f"geçersiz renk: {c!r}")
    return c


def item_from_dict(d):
    """Kayıttan öğe kurar; biçim bozuksa ValueError fırlatır."""
    if not isinstance(d, dict):
        raise ValueError("öğe sözlük değil")
    t = d.get("type")
    if t == "stroke":
        if d.get("kind") not in STROKE_KINDS:
            raise ValueError(f"bilinmeyen kalem: {d.get('kind')!r}")
        return Stroke(d["kind"], _points(d.get("points"), 1), _color(d.get("color")),
                      _number(d.get("width"), 0.1, MAX_SIZE))
    if t == "shape":
        kind = d.get("kind")
        if kind == "polygon":
            pts = _points(d.get("points"), 3)
        elif kind in SHAPE_POINT_COUNTS:
            pts = _points(d.get("points"), SHAPE_POINT_COUNTS[kind])[:SHAPE_POINT_COUNTS[kind]]
        else:
            raise ValueError(f"bilinmeyen şekil: {kind!r}")
        return Shape(kind, pts, _color(d.get("color")), _number(d.get("width"), 0.1, MAX_SIZE),
                     bool(d.get("fill", False)))
    if t == "text":
        if not isinstance(d.get("text"), str):
            raise ValueError("yazı metni yok")
        return Text(_point(d.get("pos")), d["text"], _color(d.get("color")),
                    _number(d.get("size"), 1, MAX_SIZE))
    raise ValueError(f"bilinmeyen öğe: {t!r}")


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
    # begin_edit → replace_items (çok kez) → end_edit
    def replace_items(self, new_items):
        self.items = list(new_items)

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
    def from_dict(cls, d) -> tuple["Document", int]:
        """Belgeyi kurar. Bozuk öğeler atlanır; atlanan öğe sayısı da döner."""
        if not isinstance(d, dict):
            raise ValueError("oturum sözlük değil")
        doc, skipped = cls(), 0
        boards = d.get("boards")
        for b, pages in (boards.items() if isinstance(boards, dict) else ()):
            if b not in BOARDS or not isinstance(pages, list) or not pages:
                continue
            doc.pages[b] = []
            for items in pages:
                page = Page()
                for raw in items if isinstance(items, list) else ():
                    try:
                        page.items.append(item_from_dict(raw))
                    except (ValueError, TypeError, KeyError):
                        skipped += 1
                doc.pages[b].append(page)
        index = d.get("index")
        for b, i in (index.items() if isinstance(index, dict) else ()):
            if b in BOARDS and isinstance(i, int):
                doc.index[b] = max(0, min(i, len(doc.pages[b]) - 1))
        if d.get("board") in BOARDS:
            doc.board = d["board"]
        return doc, skipped

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".oturum-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, ensure_ascii=False, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        self.dirty = False

    @classmethod
    def load(cls, path: Path) -> "Document":
        """Oturumu yükler. Okunamayan ya da kısmen bozuk dosya yedeklenir, uygulama çökmez."""
        try:
            with open(path, encoding="utf-8") as f:
                doc, skipped = cls.from_dict(json.load(f))
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError, TypeError, AttributeError):
            _backup_broken(path)
            return cls()
        if skipped:
            _backup_broken(path, copy=True)
        return doc


def _backup_broken(path: Path, copy: bool = False):
    target = path.with_name(f"{path.stem}.bozuk-{time.strftime('%Y%m%d-%H%M%S')}.json")
    try:
        (shutil.copy2 if copy else os.replace)(path, target)
    except OSError:
        pass
