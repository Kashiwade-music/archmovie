"""A camera that keeps what is being explained large and in the middle of the screen.

Framing alone guides the eye: nothing is boxed in and nothing around it is dimmed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import skia

from . import theme as T
from .canvas import Canvas
from .motion import Clock, clamp, ease, lerp

type Box = tuple[float, float, float, float]
type Region = Box | Callable[[Clock], Box | None] | None
type Pose = tuple[float, float, float]

MOVE = 0.9  # seconds a move takes
LEAD = 0.35  # a move starts this long before the words
MARGIN = (150, 60)  # room left around the region
CLOSEST = 1.9
SOFT = 90  # width over which the figure fades out at the sides when zoomed in

WHOLE: Pose = (T.W / 2, T.MIDDLE, 1.0)


def cut(mark: str, region: Region = None) -> tuple[Any, ...]:
    """Change the framing without moving, at the moment stages() swaps figures."""
    return mark, region, -0.07, 0.0


class Camera:
    """steps are (mark, region[, delay[, seconds]]).

    A region is (x, y, w, h), a function from the Clock to one, or None for the whole figure. Its centre goes to
    the middle of the screen, zoomed in until it fills the figure area (1.9x at most).
    """

    def __init__(self, *steps: tuple[Any, ...]) -> None:
        self.steps = steps

    def _pose(self, region: Region, k: Clock) -> Pose:
        if callable(region):
            region = region(k)
        if region is None:
            return WHOLE
        x, y, w, h = map(float, region)
        room = T.W - 2 * MARGIN[0], T.BOTTOM - T.TOP - 2 * MARGIN[1]
        zoom = clamp(min(room[0] / w, room[1] / h), 1.0, CLOSEST)
        return x + w / 2, y + h / 2, zoom

    def pose(self, k: Clock) -> Pose:
        """(x, y of the point in the middle, zoom)."""
        now = WHOLE
        begun: list[tuple[float, float, Region, float]] = []
        for mark, region, *rest in self.steps:
            late = rest[0] if rest else 0.0
            dur = rest[1] if len(rest) > 1 else MOVE
            s = k.since(mark) - late + (LEAD if dur else 0.0)
            if s >= 0:
                begun.append((k.t - s, s, region, dur))
        for _, s, region, dur in sorted(begun, key=lambda x: x[0]):
            p = ease(s / dur) if dur else 1.0
            to = self._pose(region, k)
            zoom = now[2] * (to[2] / now[2]) ** p
            now = lerp(now[0], to[0], p), lerp(now[1], to[1], p), zoom
        return now

    @contextmanager
    def view(self, c: Canvas, k: Clock) -> Iterator[None]:
        x, y, zoom = self.pose(k)
        with c.group(clip=(0, T.TOP - 14, T.W, T.BOTTOM - T.TOP + 28)):
            with c.group(dx=T.W / 2 - x, dy=T.MIDDLE - y, scale=zoom, origin=(x, y)):
                yield
            moved = clamp((zoom - 1) / 0.12)
            if moved > 0:
                top, bottom = T.TOP - 14, T.BOTTOM + 14
                _fade(c, (0, top, SOFT, bottom - top), (0, 0), (SOFT, 0), moved)
                _fade(c, (T.W - SOFT, top, SOFT, bottom - top), (T.W, 0), (T.W - SOFT, 0), moved)
                _fade(c, (0, top, T.W, 50), (0, top), (0, top + 50), moved)
                _fade(c, (0, bottom - 50, T.W, 50), (0, bottom), (0, bottom - 50), moved)


def _fade(c: Canvas, box: Box, solid: tuple[float, float], clear: tuple[float, float], alpha: float) -> None:
    """A band going from the background colour to transparent."""
    bg = int(c.theme.bg[1:], 16)
    colors = [(round(255 * alpha) << 24) | bg, bg]
    shader = skia.GradientShader.MakeLinear([skia.Point(*solid), skia.Point(*clear)], colors)
    c.sk.drawRect(skia.Rect.MakeXYWH(*map(float, box)), skia.Paint(Shader=shader))
