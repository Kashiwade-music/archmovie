"""A thin drawing surface over Skia. Coordinates are always 1920x1080."""

import math
import os
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import skia

from . import theme as T
from .motion import clamp, lerp

type Array = npt.NDArray[Any]

_ALIGN = {"left": 0.0, "center": 0.5, "right": 1.0}


def _font_folders() -> list[Path]:
    home = Path.home()
    if sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
        return [Path(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), local / "Microsoft/Windows/Fonts"]
    if sys.platform == "darwin":
        return [home / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts")]
    return [home / ".local/share/fonts", home / ".fonts", Path("/usr/local/share/fonts"), Path("/usr/share/fonts")]


@lru_cache
def find_font(name: str) -> Path:
    """The font file with this path, or with this name in one of the system's font folders."""
    if Path(name).is_file():
        return Path(name)
    folders = _font_folders()
    for folder in folders:
        if (folder / name).is_file():
            return folder / name
    for folder in folders:
        for path in folder.rglob(Path(name).name):
            return path
    raise FileNotFoundError(f"font {name} not found: install it, or set Theme(fonts=...)")


@lru_cache
def _typeface(name: str) -> Any:
    return skia.Typeface.MakeFromFile(str(find_font(name)))


@lru_cache(maxsize=256)
def _font(size: float, name: str) -> Any:
    font = skia.Font(_typeface(name), size)
    font.setSubpixel(True)
    font.setHinting(skia.FontHinting.kNone)
    return font


def _argb(color: str, alpha: float) -> int:
    return (round(255 * clamp(alpha)) << 24) | int(color[1:], 16)


def _path(xs: Any, ys: Any, close: bool = False) -> Any:
    path = skia.Path()
    points = [skia.Point(float(x), float(y)) for x, y in zip(xs, ys, strict=True)]
    path.addPoly(points, close)
    return path


class Canvas:
    """What a scene draws on. A colour left out comes from the theme."""

    def __init__(self, sk: Any, theme: T.Theme | None = None) -> None:
        self.sk = sk
        self.theme = theme or T.Theme()

    # ---- state ----
    @contextmanager
    def group(
        self,
        alpha: float = 1.0,
        dx: float = 0.0,
        dy: float = 0.0,
        scale: float = 1.0,
        origin: tuple[float, float] = (0, 0),
        clip: tuple[float, float, float, float] | None = None,
    ) -> "Iterator[Canvas]":
        """Fade, move, scale (about origin) and clip everything drawn inside. clip is (x, y, w, h)."""
        if alpha >= 0.999:
            self.sk.save()
        else:
            self.sk.saveLayerAlpha(None, round(255 * clamp(alpha)))
        self.sk.translate(dx + origin[0], dy + origin[1])
        self.sk.scale(scale, scale)
        self.sk.translate(-origin[0], -origin[1])
        if clip:
            self.sk.clipRect(skia.Rect.MakeXYWH(*map(float, clip)), True)
        try:
            yield self
        finally:
            self.sk.restore()

    def _fill(self, color: str, alpha: float) -> Any:
        return skia.Paint(AntiAlias=True, Color=_argb(color, alpha))

    def _stroke(self, color: str, width: float, alpha: float, dash: Sequence[float] | None = None) -> Any:
        paint = skia.Paint(
            AntiAlias=True,
            Color=_argb(color, alpha),
            Style=skia.Paint.kStroke_Style,
            StrokeWidth=width,
            StrokeCap=skia.Paint.kRound_Cap,
            StrokeJoin=skia.Paint.kRound_Join,
        )
        if dash:
            paint.setPathEffect(skia.DashPathEffect.Make(list(dash), 0))
        return paint

    # ---- text ----
    def _face(self, size: float, weight: str) -> Any:
        return _font(size, str(self.theme.fonts[weight]))

    def measure(self, s: str, size: float = T.BODY, weight: str = "bold") -> float:
        """The width of s in px."""
        return float(self._face(size, weight).measureText(s))

    def text(
        self,
        s: str,
        x: float,
        y: float,
        size: float = T.BODY,
        color: str | None = None,
        weight: str = "bold",
        align: str = "left",
        alpha: float = 1.0,
        halo: bool = False,
    ) -> None:
        """One line of text; y is its vertical middle. halo outlines it in the background colour, to go over lines."""
        if alpha <= 0.003 or not s:
            return
        x -= self.measure(s, size, weight) * _ALIGN[align]
        paint, font = self._fill(color or self.theme.ink, alpha), self._face(size, weight)
        if halo:
            self.sk.drawString(s, x, y + size * 0.37, font, self._stroke(self.theme.bg, 16, alpha))
        self.sk.drawString(s, x, y + size * 0.37, font, paint)

    def runs(
        self,
        parts: Sequence[tuple[str, str]],
        x: float,
        y: float,
        size: float = T.BODY,
        weight: str = "bold",
        align: str = "left",
        alpha: float = 1.0,
    ) -> None:
        """One line in several colours. parts are (text, colour)."""
        x -= sum(self.measure(s, size, weight) for s, _ in parts) * _ALIGN[align]
        for s, color in parts:
            self.text(s, x, y, size, color, weight, alpha=alpha)
            x += self.measure(s, size, weight)

    def equation(
        self,
        parts: Sequence[tuple[Any, ...]],
        x: float,
        y: float,
        size: float = T.LARGE,
        weight: str = "black",
        align: str = "center",
        alpha: float = 1.0,
    ) -> None:
        """Build a formula piece by piece. parts are (text, colour[, progress 0-1[, source (x, y)]]).

        A piece with a source flies from that point of the figure to its place in the formula.
        """
        x -= sum(self.measure(part[0], size, weight) for part in parts) * _ALIGN[align]
        for s, color, *rest in parts:
            p = rest[0] if rest else 1.0
            width = self.measure(s, size, weight)
            source = rest[1] if len(rest) > 1 else None
            if source and 0 < p < 1:
                cx = lerp(source[0], x + width / 2, p)
                cy = lerp(source[1], y, p) - 60 * math.sin(math.pi * p)
                self.text(s, cx, cy, size, color, weight, "center", alpha * min(1, p * 6))
            else:
                self.text(s, x, y, size, color, weight, alpha=alpha * (p if not source else p >= 1))
            x += width

    # ---- shapes ----
    def rect(
        self, x: float, y: float, w: float, h: float, color: str | None = None, alpha: float = 1.0, radius: float = 0.0
    ) -> None:
        if w < 0:
            x, w = x + w, -w
        if h < 0:
            y, h = y + h, -h
        if alpha <= 0.003 or w < 0.05 or h < 0.05:
            return
        r = min(radius, w / 2, h / 2)
        box = skia.Rect.MakeXYWH(x, y, w, h)
        self.sk.drawRoundRect(box, r, r, self._fill(color or self.theme.ink, alpha))

    def circle(self, x: float, y: float, r: float, color: str | None = None, alpha: float = 1.0) -> None:
        if r > 0 and alpha > 0.003:
            self.sk.drawCircle(x, y, r, self._fill(color or self.theme.ink, alpha))

    def dot(self, x: float, y: float, r: float = 13, color: str | None = None, alpha: float = 1.0) -> None:
        """A point with a rim in the background colour."""
        self.circle(x, y, r + 5, self.theme.bg, alpha)
        self.circle(x, y, r, color, alpha)

    def head(self, x: float, y: float, color: str | None = None, alpha: float = 1.0, r: float = 11) -> None:
        """The tip of a moving line, with a pale ring so the eye can follow it."""
        color = color or self.theme.accent
        self.circle(x, y, r * 2.3, color, 0.2 * alpha)
        self.dot(x, y, r, color, alpha)

    def ping(
        self, x: float, y: float, since: float, color: str | None = None, alpha: float = 1.0, r: float = 70
    ) -> None:
        """Spreading rings that say "here". since is the seconds since they started."""
        for late in (0.0, 0.45):
            p = clamp((since - late) / 0.9)
            if 0 < p < 1:
                box = skia.Rect.MakeLTRB(x - r * p, y - r * p, x + r * p, y + r * p)
                self.sk.drawOval(box, self._stroke(color or self.theme.alert, 7, alpha * (1 - p)))

    def line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: str | None = None,
        width: float = 4,
        alpha: float = 1.0,
        dash: Sequence[float] | None = None,
    ) -> None:
        if alpha > 0.003:
            self.sk.drawLine(x0, y0, x1, y1, self._stroke(color or self.theme.ink, width, alpha, dash))

    def measure_line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: str | None = None,
        width: float = 5,
        alpha: float = 1.0,
    ) -> None:
        """A dimension line with a tick at both ends, horizontal or vertical."""
        self.line(x0, y0, x1, y1, color, width, alpha)
        nx, ny = (0, 14) if abs(x1 - x0) >= abs(y1 - y0) else (14, 0)
        for x, y in ((x0, y0), (x1, y1)):
            self.line(x - nx, y - ny, x + nx, y + ny, color, width, alpha)

    def arrow(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: str | None = None,
        width: float = 7,
        alpha: float = 1.0,
        p: float = 1.0,
        head: float = 26,
    ) -> None:
        """An arrow that grows from its root as p goes 0 -> 1."""
        x1, y1 = lerp(x0, x1, p), lerp(y0, y1, p)
        length = math.hypot(x1 - x0, y1 - y0)
        if length < 2 or alpha <= 0.003:
            return
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        head = min(head, length)
        bx, by = x1 - ux * head, y1 - uy * head
        self.line(x0, y0, bx, by, color, width, alpha)
        n = head * 0.62
        xs, ys = (x1, bx - uy * n, bx + uy * n), (y1, by + ux * n, by - ux * n)
        self.sk.drawPath(_path(xs, ys, True), self._fill(color or self.theme.ink, alpha))

    def curve(
        self,
        xs: Any,
        ys: Any,
        color: str | None = None,
        width: float = 5,
        alpha: float = 1.0,
        dash: Sequence[float] | None = None,
    ) -> None:
        """A line through the points (xs, ys)."""
        if len(xs) > 1 and alpha > 0.003:
            self.sk.drawPath(_path(xs, ys), self._stroke(color or self.theme.ink, width, alpha, dash))

    def area(self, xs: Any, top: Any, bottom: Any, color: str | None = None, alpha: float = 0.15) -> None:
        """The surface between two curves; top and bottom may also be single numbers."""
        if len(xs) < 2 or alpha <= 0.003:
            return
        xs = np.asarray(xs, float)
        top = np.broadcast_to(top, xs.shape)
        bottom = np.broadcast_to(bottom, xs.shape)
        path = _path(np.r_[xs, xs[::-1]], np.r_[top, bottom[::-1]], True)
        self.sk.drawPath(path, self._fill(color or self.theme.ink, alpha))

    def knob(self, x: float, y: float, r: float, value: float, color: str | None = None, alpha: float = 1.0) -> None:
        """A dial. value is 0-1, from fully left to fully right."""
        if alpha <= 0.003:
            return
        start, sweep, value = 135, 270, clamp(value)
        box = skia.Rect.MakeXYWH(x - r, y - r, 2 * r, 2 * r)
        self.sk.drawArc(box, start, sweep, False, self._stroke(self.theme.panel, r * 0.2, alpha))
        if value > 0.004:
            level = self._stroke(color or self.theme.accent, r * 0.2, alpha)
            self.sk.drawArc(box, start, sweep * value, False, level)
        self.circle(x, y, r * 0.72, self.theme.ink, alpha)
        a = math.radians(start + sweep * value)
        dx, dy = math.cos(a) * r, math.sin(a) * r
        self.line(x + dx * 0.26, y + dy * 0.26, x + dx * 0.54, y + dy * 0.54, self.theme.bg, r * 0.12, alpha)


class Axes:
    """Maps data values to screen coordinates inside the box (x, y, w, h)."""

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        xlim: tuple[float, float],
        ylim: tuple[float, float],
        log: bool = False,
    ) -> None:
        self.x, self.y, self.w, self.h = x, y, w, h
        self.xlim, self.ylim, self.log = xlim, ylim, log  # log: the horizontal axis is logarithmic

    def X(self, v: Any) -> Any:
        f: Any = np.log if self.log else np.asarray
        a, b = f(self.xlim[0]), f(self.xlim[1])
        return self.x + (f(v) - a) / (b - a) * self.w

    def Y(self, v: Any) -> Any:
        a, b = self.ylim
        return self.y + self.h - (np.asarray(v) - a) / (b - a) * self.h

    def plot(
        self,
        c: Canvas,
        xs: Any,
        ys: Any,
        color: str | None = None,
        width: float = 5,
        alpha: float = 1.0,
        upto: float | None = None,
        dash: Sequence[float] | None = None,
        head: bool = True,
    ) -> None:
        """A line through data points, drawn as far as x = upto. While it grows, its tip is marked."""
        color = color or c.theme.ink
        xs, ys = np.asarray(xs, float), np.asarray(ys, float)
        growing = upto is not None and upto < xs[-1]
        if upto is not None and growing:
            n = int(np.searchsorted(xs, upto))
            if n < 1:
                return
            xs, ys = np.r_[xs[:n], upto], np.r_[ys[:n], np.interp(upto, xs, ys)]
        c.curve(self.X(xs), self.Y(ys), color, width, alpha, dash)
        if head and upto is not None and growing and upto < self.xlim[1]:
            c.head(float(self.X(xs[-1])), float(self.Y(ys[-1])), color, alpha, width * 0.8 + 4)

    def wave(
        self,
        c: Canvas,
        signal: Array,
        sr: int = T.SR,
        color: str | None = None,
        alpha: float = 1.0,
        t0: float = 0.0,
        step: float = 2.0,
        clip: tuple[float, float] | None = None,
    ) -> None:
        """An audio waveform: each step px wide column spans the lowest to the highest sample.

        signal starts at time t0. clip=(lo, hi) fills only that range of values.
        """
        edges = np.linspace(*self.xlim, int(self.w / step) + 1)
        idx = np.round((edges - t0) * sr).astype(int)
        keep = (idx[1:] > 0) & (idx[:-1] < len(signal) - 1)
        if not keep.any() or alpha <= 0.003:
            return
        first, last = np.flatnonzero(keep)[[0, -1]]
        idx = np.clip(idx[first : last + 2], 0, len(signal) - 1)
        if (np.diff(idx[1:-1]) < 1).any():
            raise ValueError("the waveform is zoomed in below one sample per column; use plot instead")
        # Include the first sample of the next column, so that the columns join up.
        after = signal[idx[1:]]
        signal = signal[: idx[-1] + 1]
        lo = np.minimum(np.minimum.reduceat(signal, idx[:-1]), after)
        hi = np.maximum(np.maximum.reduceat(signal, idx[:-1]), after)
        if clip:
            lo, hi = np.clip(lo, *clip), np.clip(hi, *clip)
        xs = self.x + (np.arange(first, last + 1) + 0.5) * step
        pad = 0.0 if clip else 1.2
        c.area(xs, self.Y(hi) - pad, self.Y(lo) + pad, color, alpha)
