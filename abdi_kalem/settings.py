"""Abdi Kalem – ayarlar ve dosya yolları."""
from __future__ import annotations

import copy
import json
import os
import re
import stat
from pathlib import Path

from .model import BOARDS

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "abdi-kalem"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "abdi-kalem"
SETTINGS_FILE = CONFIG_DIR / "ayarlar.json"
SESSION_FILE = DATA_DIR / "oturum.json"
LOG_FILE = DATA_DIR / "hata.log"


def runtime_dir() -> Path:
    """Soket ve kilit için kullanıcıya özel dizin (yalnızca sahibi erişebilir)."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if base:
        return Path(base)
    d = Path(f"/tmp/abdi-kalem-{os.getuid()}")
    d.mkdir(mode=0o700, exist_ok=True)
    st = d.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise RuntimeError(f"{d} başka bir kullanıcıya ait; güvenli değil")
    os.chmod(d, 0o700)
    return d

PALETTE = [
    "#E53935", "#FB8C00", "#FDD835", "#43A047", "#00BFA5", "#1E88E5", "#3949AB", "#8E24AA",
    "#D81B60", "#FF80AB", "#6D4C41", "#FFFFFF", "#BDBDBD", "#757575", "#212121", "#000000",
]

DEFAULTS = {
    "tool": "pen",
    "color": "#E53935",
    "widths": {"pen": 4, "highlighter": 22, "smart": 4, "fade": 5, "shape": 4, "eraser": 40, "text": 34},
    "fill": False,
    "fade_secs": 3,
    "eraser_mode": "parca",      # "parca" | "nesne"
    "board": "seffaf",
    "last_shape": "rect",
    "toolbar_pos": None,         # [merkez_x / W, üst_y / H]
    "bubble_pos": None,
    "collapsed": False,
    "hide_in_pass": False,
    "spot_radius": 170,
}

WIDTH_RANGES = {
    "pen": (1, 40), "smart": (1, 40), "fade": (1, 40), "highlighter": (6, 80),
    "shape": (1, 30), "eraser": (8, 160), "text": (12, 120),
}


KNOWN_TOOLS = ("pen", "highlighter", "smart", "fade", "laser", "line", "arrow", "rect", "ellipse",
               "triangle", "text", "eraser", "spot")
ERASER_MODES = ("parca", "nesne")
FADE_RANGE = (1, 15)
SPOT_RANGE = (50, 600)
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _num(v, default: float, lo: float, hi: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return default
    return clamp(float(v), lo, hi)


def _rel_pos(v):
    """Ekran oranı cinsinden konum: [0..1, 0..1] ya da None."""
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(
            isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return [clamp(float(v[0]), 0.0, 1.0), clamp(float(v[1]), 0.0, 1.0)]
    return None


def sanitize(key: str, value):
    """Bir ayar değerini doğrular; geçersizse varsayılanı döndürür.

    Hem dosyadan yüklerken hem uygulama içinden değiştirirken kullanılır.
    """
    d = DEFAULTS[key]
    if key == "widths":
        src = value if isinstance(value, dict) else {}
        return {k: _num(src.get(k), d[k], *WIDTH_RANGES[k]) for k in d}
    if key == "tool":
        return value if value in KNOWN_TOOLS else d
    if key == "color":
        return value.upper() if isinstance(value, str) and _HEX_COLOR.match(value) else d
    if key == "board":
        return value if value in BOARDS else d
    if key == "eraser_mode":
        return value if value in ERASER_MODES else d
    if key == "last_shape":
        return value if value in KNOWN_TOOLS else d
    if key == "fade_secs":
        return int(_num(value, d, *FADE_RANGE))
    if key == "spot_radius":
        return _num(value, d, *SPOT_RANGE)
    if key in ("toolbar_pos", "bubble_pos"):
        return _rel_pos(value)
    if isinstance(d, bool):
        return value if isinstance(value, bool) else d
    return value


class Settings(dict):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved_json = None

    @classmethod
    def load(cls) -> "Settings":
        s = cls(copy.deepcopy(DEFAULTS))
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        for k in DEFAULTS:
            if k in data:
                s[k] = sanitize(k, data[k])
        s._saved_json = s._to_json()
        return s

    def set(self, key: str, value):
        """Doğrulayarak değiştirir ve kaydedilen (sınırlanmış) değeri döndürür."""
        self[key] = sanitize(key, value)
        return self[key]

    def set_width(self, width_key: str, value: float) -> float:
        self["widths"][width_key] = _num(value, self["widths"][width_key], *WIDTH_RANGES[width_key])
        return self["widths"][width_key]

    def _to_json(self) -> str:
        return json.dumps(self, ensure_ascii=False, indent=2)

    def save(self) -> bool:
        """Değiştiyse diske yazar. Hata durumunda False (uygulama çalışmaya devam eder)."""
        text = self._to_json()
        if text == self._saved_json:
            return True
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, SETTINGS_FILE)
        except OSError:
            return False
        self._saved_json = text
        return True
