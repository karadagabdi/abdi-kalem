"""Abdi Kalem – ayarlar ve dosya yolları."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "abdi-kalem"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "abdi-kalem"
SETTINGS_FILE = CONFIG_DIR / "ayarlar.json"
SESSION_FILE = DATA_DIR / "oturum.json"
LOG_FILE = DATA_DIR / "hata.log"
SOCKET_PATH = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/abdi-kalem-{os.getuid()}") / "abdi-kalem.sock"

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


class Settings(dict):
    @classmethod
    def load(cls) -> "Settings":
        s = cls(copy.deepcopy(DEFAULTS))
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if k == "widths" and isinstance(v, dict):
                    s["widths"].update({wk: float(wv) for wk, wv in v.items() if wk in s["widths"]})
                elif k in DEFAULTS:
                    s[k] = v
        except (OSError, ValueError):
            pass
        return s

    def save(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            tmp = SETTINGS_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(self, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, SETTINGS_FILE)
        except OSError:
            pass
