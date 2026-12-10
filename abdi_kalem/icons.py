"""Abdi Kalem – SVG çizgi simgeleri (24×24 ızgara)."""
from __future__ import annotations

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

_DOTS3 = "".join(f'<circle cx="{x}" cy="12" r="1.7" fill="currentColor" stroke="none"/>' for x in (5.5, 12, 18.5))
_GRIP = "".join(f'<circle cx="{x}" cy="{y}" r="1.5" fill="currentColor" stroke="none"/>'
                for x in (9, 15) for y in (6, 12, 18))

PATHS = {
    "pen": '<path d="M4 20l1.2-4.3L15.8 5.1a2.1 2.1 0 0 1 3 3L8.3 18.8z"/><path d="M13.8 7.1l3 3"/>',
    "highlighter": '<path d="M9 14.5l7.8-9.6a1.6 1.6 0 0 1 2.3-.2l1 .9a1.6 1.6 0 0 1 .1 2.3l-8.7 8.8"/>'
                   '<path d="M9 14.5l-2.6 2.6 2.7 2.4 2.4-2.3"/>'
                   '<path d="M3 21.2h8" stroke-width="3" stroke-opacity=".55"/>',
    "smart": '<rect x="3" y="3" width="9.5" height="9.5" rx="1.2" stroke-dasharray="2.2 2.2"/>'
             '<path d="M11 21l.9-3.2 7.3-7.3a1.6 1.6 0 0 1 2.3 2.3l-7.3 7.3z"/>'
             '<path d="M18.5 2.2l.7 1.6 1.6.7-1.6.7-.7 1.6-.7-1.6-1.6-.7 1.6-.7z" fill="currentColor" stroke="none"/>',
    "fade": '<path d="M2.5 18.5c1.5-1.1 2.8-1.3 4-.6" stroke-opacity=".3"/>'
            '<path d="M8.2 17.6c1.2.4 2.3.2 3.3-.5" stroke-opacity=".65"/>'
            '<path d="M12.5 15.5l1-3.6 6-6a1.6 1.6 0 0 1 2.3 2.3l-6 6z"/>',
    "laser": '<circle cx="12" cy="12" r="3.2" fill="currentColor"/>'
             '<path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1'
             'M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    "shapes": '<rect x="3" y="10.5" width="10" height="10" rx="1.5"/><circle cx="16.5" cy="7.5" r="4.5"/>',
    "line": '<path d="M5 19L19 5"/>',
    "arrow": '<path d="M5 19L19 5"/><path d="M10 5h9v9"/>',
    "rect": '<rect x="3.5" y="6" width="17" height="12" rx="1.5"/>',
    "ellipse": '<ellipse cx="12" cy="12" rx="9" ry="6.5"/>',
    "triangle": '<path d="M12 4.5l8.5 15h-17z"/>',
    "fill": '<path d="M4 13.5L11 6.5l6.5 6.5-7 7z" fill="currentColor" fill-opacity=".35"/>'
            '<path d="M8.5 4l2.5 2.5"/>'
            '<path d="M19.5 15.5s1.5 1.9 1.5 3a1.5 1.5 0 0 1-3 0c0-1.1 1.5-3 1.5-3z" fill="currentColor"/>',
    "text": '<path d="M5 7V4.5h14V7"/><path d="M12 4.5v15"/><path d="M9 19.5h6"/>',
    "eraser": '<path d="M7.5 20H20"/>'
              '<path d="M4.6 14.6l8.8-8.8a2 2 0 0 1 2.8 0l3 3a2 2 0 0 1 0 2.8L11.4 19.4 7.5 20'
              ' 4.6 17.4a2 2 0 0 1 0-2.8z"/><path d="M9 10.2l5.3 5.3"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    "trash": '<path d="M4 7h16"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/><path d="M10 11v5.5M14 11v5.5"/>',
    "board": '<rect x="3" y="4" width="18" height="12.5" rx="1.5"/><path d="M12 16.5V20M8 20.5h8"/>',
    "present": '<circle cx="12" cy="12" r="9" stroke-opacity=".4"/>'
               '<circle cx="12" cy="12" r="4.2" fill="currentColor" fill-opacity=".9"/>',
    "curtain": '<path d="M3 4h18"/><path d="M5 4v16c3 0 4.5-7 4.5-16"/><path d="M19 4v16c-3 0-4.5-7-4.5-16"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/>'
           '<circle cx="12" cy="12" r="3"/>',
    "eye_off": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" stroke-opacity=".45"/>'
               '<path d="M4 4l16 16"/>',
    "camera": '<path d="M4 8h3.2l1.8-2.5h6l1.8 2.5H20a1 1 0 0 1 1 1v9.5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9'
              'a1 1 0 0 1 1-1z"/><circle cx="12" cy="13.5" r="3.5"/>',
    "more": _DOTS3,
    "collapse": '<path d="M6 9.5l6 6 6-6"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "pointer": '<path d="M5.5 3.5l12 10.3-5.3.6 3 5.8-2.3 1.2-3-5.9-4.4 3.6z" fill="currentColor" fill-opacity=".18"/>',
    "chev_left": '<path d="M15 5l-7 7 7 7"/>',
    "chev_right": '<path d="M9 5l7 7-7 7"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.4c-.7.3-1 .8-1 1.5v.6"/>'
            '<circle cx="12" cy="17" r=".9" fill="currentColor" stroke="none"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.8"/>'
             '<path d="M21 16l-5-5-9 9"/>',
    "power": '<path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/>',
    "center": '<path d="M4 12h4M16 12h4M12 4v4M12 16v4"/><circle cx="12" cy="12" r="2"/>',
    "grip": _GRIP,
    "page_del": '<path d="M6 3h8l4 4v14H6z"/><path d="M9.5 13h5"/>',
}

APP_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#5B8CFF"/><stop offset="1" stop-color="#8B5CF6"/></linearGradient></defs>
<rect x="6" y="6" width="116" height="116" rx="30" fill="url(#g)"/>
<path d="M24 94c9-13 17-15 23-8s14 7 22-5" fill="none" stroke="#fff" stroke-opacity=".55"
 stroke-width="7" stroke-linecap="round"/>
<path d="M69 88l4.5-15.5 29-29a8 8 0 0 1 11.3 11.3l-29 29z" fill="#fff"/>
<path d="M69 88l4.5-15.5 11 11z" fill="#FFD54F"/>
</svg>"""


def svg(name: str, color: str) -> str:
    body = PATHS[name].replace("currentColor", color)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def render_svg(data: str, size: int, dpr: float = 2.0) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    r = QSvgRenderer(QByteArray(data.encode()))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def pixmap(name: str, color: str = "#D7DBE4", size: int = 22) -> QPixmap:
    return render_svg(svg(name, color), size)


_cache: dict = {}


def icon(name: str, color: str = "#D7DBE4", on_color: str = "#FFFFFF") -> QIcon:
    key = (name, color, on_color)
    if key not in _cache:
        ic = QIcon()
        ic.addPixmap(pixmap(name, color), QIcon.Mode.Normal, QIcon.State.Off)
        ic.addPixmap(pixmap(name, on_color), QIcon.Mode.Normal, QIcon.State.On)
        ic.addPixmap(pixmap(name, "#5C6270"), QIcon.Mode.Disabled, QIcon.State.Off)
        _cache[key] = ic
    return _cache[key]


def app_icon() -> QIcon:
    return QIcon(render_svg(APP_ICON_SVG, 64))
