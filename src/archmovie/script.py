"""The script of a scene. Marks written inside the narration are what the drawing moves to.

Say("The ball {drop}falls.")          drop = the moment "falls" is spoken
Say("It is [1.2|one point two] m.")   captioned "1.2", spoken "one point two"
Play("bounce", mark="a")              play a sound; sets the marks a and a.end
Wait(1.5, mark="think")               pause
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from . import theme as T
from .audio import Sound
from .camera import Camera
from .canvas import Canvas
from .flow import Flow
from .motion import Clock
from .speech import Voice, add_readings, speak

_TOKEN = re.compile(r"\{([\w.]+)\}|\[([^|\]]+)\|([^\]]+)\]")
_STOP = re.compile(r"[。？！]|[.?!](?=\s)")
_COMMA = re.compile(r"[、，]|[,;:](?=\s)")
_CJK = re.compile(r"[぀-ヿ一-龥가-힣]")


@dataclass
class Say:
    """Narrate and caption a sentence. gap: seconds of rest after it."""

    text: str
    gap: float = 0.55


@dataclass
class Play:
    """Play a sound of Movie.clips. The mark is set at its start, and mark.end at its end."""

    clip: str
    mark: str
    gap: float = 0.6


@dataclass
class Wait:
    seconds: float
    mark: str | None = None


class Scene:
    """One figure and its narration: subclass it and write script and draw(c, k)."""

    title: str = ""  # the heading, and the chapter name
    script: Sequence[Say | Play | Wait] = ()
    reveal: str | None = None  # the mark that shows the heading; None: from the start
    flow: Flow | None = None  # an order of steps, shown in place of the heading
    camera: Camera = Camera()  # which part of the figure is in the middle, over time

    def header(self, c: Canvas, k: Clock) -> None:
        """The top edge of the screen. The camera does not move it."""
        if self.flow:
            self.flow.draw(c, k)
        else:
            heading(c, self.title, k.p(self.reveal) if self.reveal else 1.0)

    def draw(self, c: Canvas, k: Clock) -> None:
        """The figure at the time of k."""
        raise NotImplementedError


def heading(c: Canvas, text: str, alpha: float = 1.0) -> None:
    c.text(text, T.W / 2, T.HEAD_Y, T.SMALL, c.theme.sub, "bold", "center", alpha)


@dataclass
class Caption:
    start: float
    end: float
    text: str


@dataclass
class Timed:
    """A scene with the time of everything in it. start is in the movie, all other times are in the scene."""

    scene: Scene
    start: float
    length: float
    marks: dict[str, float]
    captions: list[Caption]
    audio: list[tuple[float, Sound]] = field(repr=False)


def parse(text: str, readings: Sequence[tuple[str, str]] = ()) -> tuple[str, str, list[tuple[str, int]], list[int]]:
    """(caption, spoken text, marks as (name, spoken position), spoken position of each caption character)."""
    text = add_readings(text, readings)
    shown, spoken = "", ""
    marks: list[tuple[str, int]] = []
    where: list[int] = []
    pos = 0
    for m in [*_TOKEN.finditer(text), None]:
        plain = text[pos : m.start() if m else len(text)]
        where += range(len(spoken), len(spoken) + len(plain))
        shown, spoken = shown + plain, spoken + plain
        if m is None:
            break
        if m[1]:
            marks.append((m[1], len(spoken)))
        else:
            where += [len(spoken)] * len(m[2])
            shown, spoken = shown + m[2], spoken + m[3]
        pos = m.end()
    return shown, spoken, marks, where


def split_caption(shown: str, chars: int) -> list[str]:
    """Split a caption at its punctuation into lines of at most chars characters."""
    lines, rest = [], shown
    while len(rest) > chars:
        ends = [m.end() for m in _STOP.finditer(rest) if m.end() <= chars]
        commas = [m.end() for m in _COMMA.finditer(rest) if m.end() <= chars]
        if not commas and not _CJK.search(rest):
            commas = [m.end() for m in re.finditer(r"\s", rest) if m.end() <= chars]
        if not ends and not commas:
            raise ValueError(f"no punctuation in the first {chars} characters of a caption; add a comma: {rest}")
        # The end of a sentence is best, then the comma nearest to the middle.
        cut = ends[-1] if ends else min(commas, key=lambda i: abs(i - len(rest) / 2))
        lines.append(rest[:cut])
        rest = rest[cut:]
    return [*lines, rest]


def lay_out(
    scene: Scene,
    start: float,
    clips: Mapping[str, Sound],
    voice: Voice,
    cache: Path,
    readings: Sequence[tuple[str, str]] = (),
    caption_chars: int = 30,
    lead: float = 0.7,
    tail: float = 0.7,
) -> Timed:
    """Speak the script and work out when everything in the scene happens."""
    t = lead
    marks: dict[str, float] = {}
    captions: list[Caption] = []
    audio: list[tuple[float, Sound]] = []

    def mark(name: str, at: float) -> None:
        if name in marks:
            raise ValueError(f"the mark {name} is used twice in {type(scene).__name__}")
        marks[name] = at

    for item in scene.script:
        if isinstance(item, Wait):
            if item.mark:
                mark(item.mark, t)
            t += item.seconds
        elif isinstance(item, Play):
            if item.clip not in clips:
                raise KeyError(f"no sound {item.clip!r} in clips; it has {sorted(clips)}")
            sound = clips[item.clip]
            length = len(sound) / T.SR
            mark(item.mark, t)
            mark(item.mark + ".end", t + length)
            audio.append((t, sound))
            t += length + item.gap
        else:
            shown, spoken, names, where = parse(item.text, readings)
            pieces = split_caption(shown, caption_chars)
            heads = [where[sum(map(len, pieces[:i]))] for i in range(len(pieces))]
            asked = sorted({i for i in [*heads, *(i for _, i in names)] if 0 < i < len(spoken)})
            sound, times = speak(spoken, asked, voice, cache)
            length = len(sound) / T.SR
            when = {0: t, len(spoken): t + length}
            when |= {i: t + float(at) for i, at in zip(asked, times, strict=True)}
            for name, i in names:
                mark(name, when[i])
            starts = [when[i] for i in heads]
            ends = [*starts[1:], t + length + min(0.3, item.gap)]
            captions += [Caption(s, e, x.strip()) for s, e, x in zip(starts, ends, pieces, strict=True)]
            audio.append((t, sound))
            t += length + item.gap
    return Timed(scene, start, t + tail, marks, captions, audio)
