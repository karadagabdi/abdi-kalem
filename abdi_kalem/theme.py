"""Abdi Kalem – renkler ve arayüz stili (Qt stil sayfası)."""

ACCENT = "#5B8CFF"
ACCENT_HOVER = "#739DFF"
ACCENT2 = "#8B5CF6"
ACCENT_RGB = (91, 140, 255)
TOAST_BG = (18, 20, 27)
TEXT = "#D7DBE4"
TEXT_DIM = "#AEB4C0"
ICON_DISABLED = "#5C6270"
DANGER = "#FF8A80"
LASER = "#FF2D2D"
SWITCH_IDLE = "#3A3F4E"

STYLE = f"""
QFrame#panel {{ background: rgba(23,25,33,244); border: 1px solid rgba(255,255,255,22); border-radius: 18px; }}
QToolButton {{ border: none; border-radius: 11px; background: transparent; color: #D7DBE4; }}
QToolButton:hover {{ background: rgba(255,255,255,22); }}
QToolButton:checked {{ background: {ACCENT}; }}
QToolButton:checked:hover {{ background: {ACCENT_HOVER}; }}
QLabel {{ color: #C9CED8; font-size: 12px; background: transparent; }}
QLabel#title {{ color: #8A91A0; font-size: 10.5px; font-weight: 700; letter-spacing: 1px; }}
QLabel#value {{ color: #FFFFFF; font-size: 12px; font-weight: 600; }}
QLabel#hint {{ background: rgba(12,14,19,238); color: #F2F4F8; padding: 5px 10px; border-radius: 8px;
              font-size: 12px; border: 1px solid rgba(255,255,255,18); }}
QLabel#note {{ color: #8A91A0; font-size: 11px; }}
QSlider {{ min-height: 20px; }}
QSlider::groove:horizontal {{ height: 6px; background: rgba(255,255,255,30); border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #FFFFFF; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }}
QSlider#hue::groove:horizontal {{ height: 10px; border-radius: 5px;
  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FF0000, stop:0.17 #FFFF00, stop:0.33 #00FF00,
              stop:0.5 #00FFFF, stop:0.67 #0000FF, stop:0.83 #FF00FF, stop:1 #FF0000); }}
QSlider#hue::sub-page:horizontal {{ background: transparent; }}
QSlider#hue::handle:horizontal {{ margin: -4px 0; border: 2px solid rgba(0,0,0,90); }}
QPushButton#row {{ text-align: left; padding: 8px 12px; border: none; border-radius: 10px; color: #DDE1EA;
                  background: transparent; font-size: 13px; }}
QPushButton#row:hover {{ background: rgba(255,255,255,20); }}
QPushButton#row:checked {{ background: rgba(91,140,255,60); color: #FFFFFF; }}
QPushButton#danger {{ text-align: left; padding: 8px 12px; border: none; border-radius: 10px; color: #FF8A80;
                     background: transparent; font-size: 13px; }}
QPushButton#danger:hover {{ background: rgba(255,82,82,40); }}
QPushButton#seg {{ padding: 7px 12px; border-radius: 9px; background: rgba(255,255,255,16); color: #DDE1EA;
                  border: none; font-size: 12px; }}
QPushButton#seg:checked {{ background: {ACCENT}; color: white; }}
QFrame#help {{ background: rgba(20,22,29,248); border: 1px solid rgba(255,255,255,26); border-radius: 22px; }}
"""
