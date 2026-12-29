"""A strip that shows the order of steps, and which one is being explained.

It opens in the middle of the screen and folds up into the heading. From then on, and in the recap, the strip moves
so that the current step stays in the middle.
"""

from collections.abc import Sequence
from itertools import pairwise

from . import theme as T
from .canvas import Canvas
from .motion import Clock, clamp, ease, lerp, mix

GAP = 46


class Flow:
    """steps are (name, short note, mark where the step begins); 2 to 5 of them fit on the screen.

    The steps appear one by one from the mark show and fold up at the mark dock. name is the title of the strip.
    recap is (mark, ((mark, short note), ...)) with one note per step: it brings the steps back to the middle one at
    a time, under recap_title. A line break in a note is "\\n".
    """

    def __init__(
        self,
        *steps: tuple[str, str, str],
        name: str,
        recap: tuple[str, Sequence[tuple[str, str]]] | None = None,
        recap_title: str | None = None,
        show: str = "flow",
        dock: str = "dock",
    ) -> None:
        if len(steps) < 2:
            raise ValueError("a Flow needs at least two steps")
        if recap and len(recap[1]) != len(steps):
            raise ValueError(f"the recap has {len(recap[1])} notes for {len(steps)} steps")
        self.steps, self.name, self.recap = steps, name, recap
        self.recap_title = recap_title or name
        self.show, self.dock = show, dock

    def draw(self, c: Canvas, k: Clock) -> None:
        again = k.p(self.recap[0], 0.7, 0.1) if self.recap else 0.0
        small = k.p(self.dock, 0.8) * (1 - ease(2 * again))
        opening = 1 - k.p(self.dock, 0.6)
        if opening > 0:
            self._opening(c, k, opening, 1 - opening)
        if small > 0:
            self._docked(c, k, small)
        if self.recap and again > 0:
            self._recap(c, k, self.recap[1], again)

    def _opening(self, c: Canvas, k: Clock, alpha: float, leave: float) -> None:
        n, w, color = len(self.steps), 290, c.theme
        full = n * w + (n - 1) * GAP
        left = (T.W - full) / 2
        with c.group(alpha=alpha, dy=-120 * leave, scale=1 - 0.35 * leave, origin=(T.W / 2, 460)):
            c.text(self.name, T.W / 2, 250, T.LARGE, color.ink, "black", "center", k.p(self.show, 0.5))
            for i, (step, note, _) in enumerate(self.steps):
                p = k.p(self.show, 0.5, 0.5 + 0.4 * i)
                x = left + i * (w + GAP)
                self._card(c, x + w / 2, 460, w, 130, step, 46, color.panel, color.ink, p)
                self._note(c, note, x + w / 2, 575, color.sub, "regular", p)
                if i:
                    c.arrow(x - GAP + 5, 460, x - 5, 460, color.sub, 6, p, head=20)

    def _docked(self, c: Canvas, k: Clock, alpha: float) -> None:
        at = sum(ease((k.since(mark) + 0.3) / 0.7) for *_, mark in self.steps[1:])
        gap = 58
        widths = [c.measure(name, T.SMALL) for name, *_ in self.steps]
        centers = [0.0]
        for a, b in pairwise(widths):
            centers.append(centers[-1] + a / 2 + gap + b / 2)
        i = min(int(at), len(centers) - 2)
        origin = T.W / 2 - lerp(centers[i], centers[i + 1], at - i)
        # The strip stays on the screen even at its first and last steps.
        most = T.W - 80 - centers[-1] - widths[-1] / 2
        origin = max(80 + widths[0] / 2, min(origin, most))
        for j, (name, *_) in enumerate(self.steps):
            on = clamp(1 - abs(at - j))
            x = origin + centers[j]
            color = mix(c.theme.muted, c.theme.accent, on)
            c.text(name, x, T.HEAD_Y, T.SMALL, color, "bold", "center", alpha)
            if j:
                edge = x - widths[j] / 2
                c.arrow(edge - gap + 14, T.HEAD_Y, edge - 14, T.HEAD_Y, c.theme.faint, 5, alpha, head=16)

    def _recap(self, c: Canvas, k: Clock, notes: Sequence[tuple[str, str]], alpha: float) -> None:
        at = sum(ease((k.since(mark) + 0.3) / 0.7) for mark, _ in notes[1:])
        w, color = 600, c.theme
        c.text(self.recap_title, T.W / 2, T.HEAD_Y, T.SMALL, color.sub, "bold", "center", alpha)
        for j, ((step, *_), (mark, note)) in enumerate(zip(self.steps, notes, strict=True)):
            on = clamp(1 - abs(at - j))
            x = T.W / 2 + (j - at) * (w + 110)
            size = lerp(0.72, 1, on)
            with c.group(alpha=alpha, scale=size, origin=(x, 420)):
                fill, ink = mix(color.panel, color.accent, on), mix(color.sub, color.bg, on)
                self._card(c, x, 420, w, 190, step, T.LARGE + 8, fill, ink, 1)
                if j:
                    c.arrow(x - w / 2 - 96, 420, x - w / 2 - 14, 420, color.faint, 9, 1)
            said = k.p(mark, 0.5) * on * alpha
            self._note(c, note, x, 620, color.ink, "black", said, T.LARGE, 100)

    def _card(
        self, c: Canvas, x: float, y: float, w: float, h: float, name: str, size: float, fill: str, ink: str, p: float
    ) -> None:
        c.rect(x - w / 2, y - h / 2, w, h, fill, p, 20)
        size *= min(1, (w - 48) / c.measure(name, size))
        c.text(name, x, y, size, ink, align="center", alpha=p)

    def _note(
        self,
        c: Canvas,
        note: str,
        x: float,
        y: float,
        color: str,
        weight: str,
        alpha: float,
        size: float = T.SMALL,
        step: float = 58,
    ) -> None:
        for i, line in enumerate(note.split("\n")):
            c.text(line, x, y + i * step, size, color, weight, "center", alpha)
