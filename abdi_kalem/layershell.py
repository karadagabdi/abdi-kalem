"""KDE layer-shell-qt kütüphanesine ctypes köprüsü.

Wayland'de bir pencereyi "overlay" katmanına (her şeyin, tam ekran
uygulamaların bile üstü) koymak için LayerShellQt::Window C++ API'sini
doğrudan çağırır. Kütüphane yoksa ``attach`` None döner.
"""
from __future__ import annotations

import ctypes

LAYER_BACKGROUND, LAYER_BOTTOM, LAYER_TOP, LAYER_OVERLAY = 0, 1, 2, 3
ANCHOR_TOP, ANCHOR_BOTTOM, ANCHOR_LEFT, ANCHOR_RIGHT = 1, 2, 4, 8
ANCHOR_ALL = ANCHOR_TOP | ANCHOR_BOTTOM | ANCHOR_LEFT | ANCHOR_RIGHT
KBD_NONE, KBD_EXCLUSIVE, KBD_ONDEMAND = 0, 1, 2

_SYM = {
    "get": "_ZN12LayerShellQt6Window3getEP7QWindow",
    "layer": "_ZN12LayerShellQt6Window8setLayerENS0_5LayerE",
    "anchors": "_ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE",
    "zone": "_ZN12LayerShellQt6Window16setExclusiveZoneEi",
    "kbd": "_ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE",
}


class LayerShell:
    def __init__(self, ptr: int, fns: dict):
        self._ptr = ptr
        self._f = fns

    @classmethod
    def attach(cls, widget, screen=None) -> "LayerShell | None":
        """Pencere gösterilmeden ÖNCE çağrılmalıdır."""
        from PyQt6 import sip
        from PyQt6.QtGui import QGuiApplication

        if QGuiApplication.platformName() != "wayland":
            return None
        try:
            lib = ctypes.CDLL("libLayerShellQtInterface.so.6")
            fns = {k: getattr(lib, v) for k, v in _SYM.items()}
        except (OSError, AttributeError):
            return None
        fns["get"].restype = ctypes.c_void_p
        fns["get"].argtypes = [ctypes.c_void_p]
        for k in ("layer", "anchors", "zone", "kbd"):
            fns[k].restype = None
            fns[k].argtypes = [ctypes.c_void_p, ctypes.c_int]

        widget.winId()  # QWindow + platform penceresini oluştur
        wh = widget.windowHandle()
        if wh is None:
            return None
        if screen is not None:
            wh.setScreen(screen)
        ptr = fns["get"](sip.unwrapinstance(wh))
        if not ptr:
            return None
        return cls(ptr, fns)

    def set_layer(self, layer: int):
        self._f["layer"](self._ptr, layer)

    def set_anchors(self, anchors: int):
        self._f["anchors"](self._ptr, anchors)

    def set_exclusive_zone(self, zone: int):
        self._f["zone"](self._ptr, zone)

    def set_keyboard(self, mode: int):
        self._f["kbd"](self._ptr, mode)
