"""A bouncing ball: marks in the narration, a growing curve, a sound, and a formula built from the figure.

uv run python examples/00_quickstart/quickstart.py --sheet 1
"""

from functools import cache
from pathlib import Path

import numpy as np

import archmovie as am
from archmovie import theme as T
from archmovie.audio import Sound, fade

HEIGHT = T.BLUE  # one colour, one meaning
KEEP = 0.6  # each bounce reaches this share of the last height
G = 9.8


@cache
def bounces() -> list[tuple[float, float, float]]:
    """(start, duration, height) of each arc. The first one starts at its top."""
    fall = float(np.sqrt(2 / G))
    arcs = [(-fall, 2 * fall, 1.0)]
    for n in range(1, 5):
        start = arcs[-1][0] + arcs[-1][1]
        arcs.append((start, 2 * float(np.sqrt(2 * KEEP**n / G)), KEEP**n))
    return arcs


LENGTH = sum(bounces()[-1][:2])


def height(t: Sound) -> Sound:
    """The height of the ball in metres at each time."""
    y = np.zeros_like(t)
    for start, dur, top in bounces():
        x = (t - start) / dur
        y += np.where((x >= 0) & (x < 1), 4 * top * x * (1 - x), 0)
    return y


def clips(work: Path) -> dict[str, Sound]:
    t = np.arange(int(LENGTH * T.SR)) / T.SR
    x = np.zeros_like(t)
    for start, _, top in bounces()[1:]:
        z = np.maximum(0, t - start)
        x += (t >= start) * top * np.sin(2 * np.pi * 180 * z) * np.exp(-z * 40)
    return {"bounce": fade(x) * 0.3}


class Bounce(am.Scene):
    title = "How high is the third bounce?"
    script = [
        am.Say("Hold a ball {hold}one metre above the floor."),
        am.Say("Let go, and watch how high it comes back.", gap=0.3),
        am.Play("bounce", mark="ball"),
        am.Say("Each bounce {keep}reaches 60% of the height before it.", gap=1.0),
        am.Say("Multiply that {cube}three times, and only about a fifth is left.", gap=2.0),
    ]

    def draw(self, c: am.Canvas, k: am.Clock) -> None:
        ax = am.Axes(260, 200, 1400, 480, (0, LENGTH), (0, 1))
        c.line(200, 680, 1720, 680, T.FAINT, 5)
        now = k.playing("ball")
        t = 0.0 if k.since("ball") < 0 else LENGTH if now is None else now
        ts = np.linspace(0, LENGTH, 600)
        ax.plot(c, ts, height(ts), T.INK, 7, upto=t, head=False)
        c.dot(float(ax.X(t)), float(ax.Y(height(np.array([min(t, LENGTH - 1e-6)]))[0])), 22)

        held = k.p("hold") * (1 - k.p("ball", 0.3))
        c.measure_line(330, 200, 330, 680, HEIGHT, alpha=held)
        c.text("1 m", 360, 440, T.LARGE, HEIGHT, "black", alpha=held)

        tops = [(float(ax.X(start + dur / 2)), float(ax.Y(top)) - 44) for start, dur, top in bounces()[1:4]]
        for i, (x, y) in enumerate(tops):
            c.text("× 0.6", x, y, T.BODY, HEIGHT, "black", "center", k.p("keep", 0.4, 0.3 * i))
        parts: list[tuple[object, ...]] = []
        for i, source in enumerate(tops):
            if i:
                parts.append((" × ", T.INK, k.p("cube", 0.4, 0.3 * i)))
            parts.append(("0.6", HEIGHT, k.p("cube", 0.8, 0.3 * i), source))
        parts.append((" ≈ 0.22", T.INK, k.p("cube", 0.5, 1.6)))
        c.equation(parts, T.W / 2, 810, 90)


MOVIE = am.Movie(
    name="quickstart",
    title="A bouncing ball",
    scenes=[Bounce],
    root=Path(__file__).parent,
    clips=clips,
    terms={"height": HEIGHT, "60%": HEIGHT},
    theme=am.Theme(caption_chars=60),
    voice=am.Silent(15),  # no speech engine needed; implement am.Voice to use an English one
)

if __name__ == "__main__":
    MOVIE.main()
