"""Abdi Kalem – araç tanımları (tek kaynak).

Yeni bir araç eklemek için buraya bir satır, ``icons.PATHS``'e bir simge ve
gerekiyorsa ``settings.WIDTH_RANGES``'e bir kalınlık aralığı eklemek; çizim
davranışını da ``canvas`` içinde yazmak yeterlidir. Araç çubuğu, klavye
kısayolları ve yardım metni bu tablodan üretilir.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    id: str
    name: str                 # araç ipucunda görünen ad
    short: str                # yardım tablosundaki kısa ad
    icon: str
    key: str                  # tek harflik kısayol (Türkçe harfler dahil)
    group: str                # freehand | pointer | shape | edit | present
    width_key: str | None     # settings["widths"] anahtarı; kalınlığı yoksa None
    cursor: str               # dot | ring | cross | ibeam | blank
    note: str = ""            # stil panelinde gösterilen açıklama


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("pen", "Kalem", "Kalem", "pen", "P", "freehand", "pen", "dot",
             "İpucu: çizginin sonunda yarım saniye bekleyip bırakırsanız şekle dönüşür."),
    ToolSpec("highlighter", "Fosforlu kalem", "Fosforlu", "highlighter", "H", "freehand", "highlighter", "dot"),
    ToolSpec("smart", "Akıllı kalem – kare, daire, üçgen çizin, kendisi düzeltir", "Akıllı kalem", "smart", "S",
             "freehand", "smart", "dot",
             "Kabaca kare, daire, üçgen ya da çizgi çizin; kalem düzgün şekle çevirir."),
    ToolSpec("fade", "Kaybolan kalem – birkaç saniye sonra silinir", "Kaybolan kalem", "fade", "F", "freehand",
             "fade", "dot"),
    ToolSpec("laser", "Lazer işaretçi", "Lazer", "laser", "L", "pointer", None, "blank",
             "Lazer işaretçi kırmızı iz bırakır, iz kendiliğinden söner."),
    ToolSpec("line", "Çizgi", "Çizgi", "line", "Ç", "shape", "shape", "cross"),
    ToolSpec("arrow", "Ok", "Ok", "arrow", "A", "shape", "shape", "cross"),
    ToolSpec("rect", "Dikdörtgen", "Dikdörtgen", "rect", "R", "shape", "shape", "cross"),
    ToolSpec("ellipse", "Elips / daire", "Elips", "ellipse", "O", "shape", "shape", "cross"),
    ToolSpec("triangle", "Üçgen", "Üçgen", "triangle", "Ü", "shape", "shape", "cross"),
    ToolSpec("text", "Yazı", "Yazı", "text", "T", "edit", "text", "ibeam"),
    ToolSpec("eraser", "Silgi – sağ tık da siler", "Silgi", "eraser", "E", "edit", "eraser", "ring"),
    ToolSpec("spot", "Spot ışığı", "Spot ışığı", "present", "M", "present", None, "blank",
             "Spot ışığı: fare tekerleği ile dairenin boyutunu değiştirin."),
)

TOOLS_BY_ID = {t.id: t for t in TOOLS}
TOOL_IDS = tuple(TOOLS_BY_ID)
FREEHAND = tuple(t.id for t in TOOLS if t.group == "freehand")
SHAPE_TOOLS = tuple(t.id for t in TOOLS if t.group == "shape")
TOOLBAR_PENS = tuple(t.id for t in TOOLS if t.group in ("freehand", "pointer"))
EDIT_TOOLS = tuple(t.id for t in TOOLS if t.group == "edit")


def tool(tool_id: str) -> ToolSpec:
    return TOOLS_BY_ID[tool_id]


def hint(tool_id: str) -> str:
    t = TOOLS_BY_ID[tool_id]
    return f"{t.name}  ({t.key})"


def key_code(letter: str) -> int:
    """Qt tuş kodu: Latin-1 harfler için büyük harfin Unicode değeri (Ç → 0xC7)."""
    return ord(letter.upper())


TOOL_KEY_CODES = {key_code(t.key): t.id for t in TOOLS}
