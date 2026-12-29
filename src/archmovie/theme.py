"""Screen size, layout, text sizes and colours.

Coordinates are always 1920x1080. The screen is one centred column: heading, figure, caption.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

W, H, FPS, SR = 1920, 1080, 60, 48000

HEAD_Y = 54
TOP, BOTTOM = 110, 930  # the figure area
MIDDLE = (TOP + BOTTOM) / 2
CAPTION_Y = 1000

# Text sizes. Below 40 px, text is hard to read on a phone.
SMALL, BODY, LARGE, HERO = 40, 50, 72, 120

# The default palette. Give each hue one meaning per video, and name it yourself: TOTAL = T.BLUE.
BG = "#F7F8FA"
INK = "#1A1D26"  # the subject itself, body text
SUB = "#5B6372"  # secondary text
MUTED = "#A3AAB8"  # text that can be ignored for now
FAINT = "#C9CED8"  # axes, shadows of an earlier state
PANEL = "#E9ECF1"  # surfaces
BLUE = "#3056D3"
RED = "#C81E3A"
ORANGE = "#D97706"
TEAL = "#0B9A84"


def _noto_sans_jp() -> dict[str, str | Path]:
    return {"regular": "NotoSansJP-Medium.otf", "bold": "NotoSansJP-Bold.otf", "black": "NotoSansJP-Black.otf"}


@dataclass(frozen=True)
class Theme:
    """Colours (#RRGGBB) and fonts the library draws with when a call names none."""

    bg: str = BG
    ink: str = INK
    sub: str = SUB
    muted: str = MUTED
    faint: str = FAINT
    panel: str = PANEL
    accent: str = BLUE  # the current step of a Flow, the moving tip of a line, a knob
    alert: str = RED  # ping
    fonts: Mapping[str, str | Path] = field(default_factory=_noto_sans_jp)  # weight -> file name or path
    caption_size: int = 42
    caption_chars: int = 30  # the longest caption line; about 60 suits Latin text
