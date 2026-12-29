"""Motion as functions of time. Nothing depends on the previous frame, so frames can be drawn in any order."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, overload

if TYPE_CHECKING:
    from .canvas import Canvas

type Curve = Callable[[float], float]
type Draw = Callable[["Canvas", "Clock"], None]


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def ease(x: float) -> float:
    """Start slowly, stop slowly."""
    x = clamp(x)
    return x * x * x * (x * (6 * x - 15) + 10)


def out(x: float) -> float:
    """Start at once, stop slowly."""
    return 1 - (1 - clamp(x)) ** 3


def linear(x: float) -> float:
    return clamp(x)


@overload
def lerp(a: float, b: float, p: float) -> float: ...
@overload
def lerp(a: Any, b: Any, p: Any) -> Any: ...
def lerp(a: Any, b: Any, p: Any) -> Any:
    """a at p = 0, b at p = 1. Works on numbers and NumPy arrays."""
    return a + (b - a) * p


def mix(a: str, b: str, p: float) -> str:
    """Blend two #RRGGBB colours."""
    p = clamp(p)
    pair = [(int(a[i : i + 2], 16), int(b[i : i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * p):02X}" for x, y in pair)


def window(t: float, start: float, end: float, fade: float = 0.35) -> float:
    """1 from start to end, fading to 0 on both sides."""
    return ease((t - start) / fade) * (1 - ease((t - end) / fade))


class Clock:
    """The time inside a scene, and the times of the marks written in its script."""

    def __init__(self, t: float, marks: dict[str, float], length: float) -> None:
        self.t, self.marks, self.length = t, marks, length

    def at(self, mark: str) -> float:
        if mark not in self.marks:
            raise KeyError(f"no mark {{{mark}}} in the script; it has {sorted(self.marks)}")
        return self.marks[mark]

    def since(self, mark: str) -> float:
        """Seconds since the mark; negative before it."""
        return self.t - self.at(mark)

    def p(self, mark: str, dur: float = 0.7, delay: float = 0.0, curve: Curve = ease) -> float:
        """0 -> 1 over dur seconds, starting delay seconds after the mark."""
        return curve((self.since(mark) - delay) / dur)

    def between(self, a: str, b: str, fade: float = 0.35) -> float:
        """1 from mark a to mark b, 0 elsewhere."""
        return window(self.t, self.at(a), self.at(b), fade)

    def playing(self, clip: str) -> float | None:
        """The position in seconds of Play(..., mark=clip), or None while it is not playing."""
        s = self.since(clip)
        return s if 0 <= s < self.at(clip + ".end") - self.at(clip) else None


def stages(c: Canvas, k: Clock, *steps: tuple[str, str | None, Draw]) -> None:
    """Swap figures in order. Each step is (first mark, last mark or None, draw function).

    The old figure leaves to the left and the next one enters from the right, the direction a Flow reads in.
    """
    for start, end, draw in steps:
        come = ease((k.since(start) + 0.1) / 0.5)
        leave = 0.0 if end is None else ease((k.since(end) + 0.4) / 0.35)
        alpha = come * (1 - leave)
        if alpha > 0.003:
            with c.group(alpha=alpha, dx=60 * (1 - come) - 60 * leave):
                draw(c, k)
