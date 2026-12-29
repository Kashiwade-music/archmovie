"""Join scenes, draw them in parallel, and write one MP4."""

import argparse
import io
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import skia

from . import theme as T
from .audio import Sound
from .canvas import Array, Canvas
from .motion import Clock, ease, window
from .script import Scene, Timed, lay_out
from .speech import KANJI, READINGS, Voice, Voicevox, parse_voice

FADE = 0.4  # seconds of fade at both ends of a scene


@dataclass
class Movie:
    """A video. Scenes and functions must be defined at the top level of a module: other processes import them.

    It is written to <root>/movie/<name>.mp4, with working files in <root>/.build.
    """

    name: str
    title: str
    scenes: Sequence[type[Scene]]
    root: Path = Path(".")
    prepare: Callable[[Path], None] | None = None  # make slow material once and save it in the given folder
    clips: Callable[[Path], Mapping[str, Sound]] | None = None  # the sounds Play can play, from the same folder
    terms: Mapping[str, str] = field(default_factory=dict)  # caption words -> the colour they have in the figures
    theme: T.Theme = field(default_factory=T.Theme)
    voice: Voice | None = None  # Voicevox() by default; ARCHMOVIE_VOICE and --voice come first
    readings: Sequence[tuple[str, str]] = field(default_factory=lambda: list(READINGS))  # (regex, how to say it)

    def __post_init__(self) -> None:
        if not self.scenes:
            raise ValueError("a movie needs at least one scene")
        self.root = Path(self.root).resolve()

    @property
    def build(self) -> Path:
        """The folder of working files; prepare and clips receive it."""
        return self.root / ".build" / self.name

    @property
    def output(self) -> Path:
        return self.root / "movie" / f"{self.name}.mp4"

    def ready(self, fresh: bool = False) -> None:
        """Run prepare if it has not run yet, or if fresh."""
        self.build.mkdir(parents=True, exist_ok=True)
        stamp = self.build / "prepared"
        if fresh or not stamp.exists():
            if self.prepare:
                self.prepare(self.build)
            stamp.touch()

    def timeline(self) -> list[Timed]:
        """Speak every script and place the scenes one after another."""
        spec = os.environ.get("ARCHMOVIE_VOICE")
        voice = parse_voice(spec) if spec else self.voice or Voicevox()
        clips = self.clips(self.build) if self.clips else {}
        speech = self.root / ".build" / "speech"
        scenes: list[Timed] = []
        start = 0.0
        for scene in self.scenes:
            timed = lay_out(scene(), start, clips, voice, speech, self.readings, self.theme.caption_chars)
            timed.length = math.ceil(timed.length * T.FPS) / T.FPS
            scenes.append(timed)
            start += timed.length
        return scenes

    def stills(self, *times: float) -> list[Path]:
        """Save the frames at these seconds as PNG files."""
        self.ready()
        return _stills(self, self.timeline(), times)

    def sheet(self, every: float = 3.0, start: float = 0.0, end: float | None = None) -> list[Path]:
        """Save contact sheets with one frame every so many seconds."""
        self.ready()
        return _sheets(self, self.timeline(), every, start, end)

    def render(self) -> Path:
        """Write the MP4. Needs FFmpeg."""
        self.ready()
        return _render(self, self.timeline())

    def main(self, argv: Sequence[str] | None = None) -> None:
        """The command line of this movie: stills, a contact sheet, or the MP4."""
        ap = argparse.ArgumentParser(description=self.title)
        ap.add_argument("--still", type=float, nargs="+", metavar="SEC", help="save the frames at these seconds")
        ap.add_argument("--sheet", type=float, metavar="SEC", help="save contact sheets, one frame every SEC seconds")
        ap.add_argument("--range", type=float, nargs=2, metavar="SEC", help="limit --sheet to this part")
        ap.add_argument("--fresh", action="store_true", help="run prepare again")
        ap.add_argument("--voice", help='"voicevox:ID", "aivis:ID" or "silent"')
        args = ap.parse_args(argv)
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(errors="replace")  # titles may not fit the console's encoding
        if args.voice:
            os.environ["ARCHMOVIE_VOICE"] = args.voice  # inherited by the drawing processes
        self.ready(args.fresh)
        timeline = self.timeline()
        for x in timeline:
            print(f"{_clock(x.start):>6}  {x.length:5.1f} s  {x.scene.title}")
        print(f"{_clock(_length(timeline)):>6}  end")
        if args.still:
            paths = _stills(self, timeline, args.still)
        elif args.sheet:
            paths = _sheets(self, timeline, args.sheet, *(args.range or ()))
        else:
            began = time.time()
            paths = [_render(self, timeline)]
            print(f"{paths[0].stat().st_size / 1e6:.1f} MB in {time.time() - began:.0f} s")
        for path in paths:
            print(path)


def _length(timeline: list[Timed]) -> float:
    return timeline[-1].start + timeline[-1].length


def _clock(sec: float) -> str:
    return f"{int(sec // 60)}:{int(sec % 60):02}"


# ---- one frame ----
def paint(c: Canvas, timeline: list[Timed], sec: float, terms: Mapping[str, str]) -> None:
    """Draw the frame at sec."""
    c.sk.clear(int("FF" + c.theme.bg[1:], 16))
    now = next((x for x in reversed(timeline) if x.start <= sec + 1e-6), timeline[0])
    t = sec - now.start
    head = 1.0 if now is timeline[0] else ease(t / FADE)
    tail = ease((now.length - t) / (1.2 if now is timeline[-1] else FADE))
    with c.group(alpha=head * tail):
        clock = Clock(t, now.marks, now.length)
        now.scene.header(c, clock)
        with now.scene.camera.view(c, clock):
            now.scene.draw(c, clock)
    for cap in now.captions:
        alpha = window(t, cap.start - 0.05, cap.end - 0.12, 0.12)
        if alpha > 0:
            _caption(c, cap.text, terms, alpha)


def _whole_word(word: str) -> str:
    """A pattern for word that does not match inside a longer word."""
    edge = KANJI if len(word) == 1 and re.match(KANJI, word) else "[A-Za-z0-9]"
    before = f"(?<!{edge})" if re.match(edge, word) else ""
    after = f"(?!{edge})" if re.match(edge, word[-1]) else ""
    return before + re.escape(word) + after


def color_terms(text: str, terms: Mapping[str, str]) -> list[tuple[str, str | None]]:
    """Split text into (part, colour); a part that is not a term has the colour None."""
    if not terms:
        return [(text, None)]
    words = [_whole_word(w) for w in sorted(terms, key=len, reverse=True)]
    return [(s, terms.get(s)) for s in re.split(f"({'|'.join(words)})", text) if s]


def _caption(c: Canvas, text: str, terms: Mapping[str, str], alpha: float) -> None:
    size = c.theme.caption_size
    styled = [(s, color, "bold" if color else "regular") for s, color in color_terms(text, terms)]
    x = T.W / 2 - sum(c.measure(s, size, weight) for s, _, weight in styled) / 2
    for s, color, weight in styled:
        c.text(s, x, T.CAPTION_Y, size, color or c.theme.sub, weight, alpha=alpha)
        x += c.measure(s, size, weight)


def _surface(theme: T.Theme, scale: float = 1.0) -> tuple[Array, Any, Canvas]:
    """(pixels, the surface that draws into them, its canvas). Keep the surface alive while drawing."""
    pixels = np.zeros((round(T.H * scale), round(T.W * scale), 4), np.uint8)
    surface = skia.Surface(pixels, colorType=skia.kBGRA_8888_ColorType)
    surface.getCanvas().scale(scale, scale)
    return pixels, surface, Canvas(surface.getCanvas(), theme)


def shot(movie: Movie, timeline: list[Timed], sec: float, scale: float = 1.0) -> Array:
    """The frame at sec as BGRA pixels."""
    pixels, _surface_alive, c = _surface(movie.theme, scale)
    paint(c, timeline, sec, movie.terms)
    return pixels


def _save(pixels: Array, path: Path) -> Path:
    skia.Image.fromarray(pixels, colorType=skia.kBGRA_8888_ColorType).save(str(path), skia.kPNG)
    return path


# ---- in the drawing processes ----
_loaded: tuple[Movie, list[Timed]] | None = None


def _load(movie: Movie) -> None:
    """Lay out the script once per process."""
    global _loaded
    _loaded = movie, movie.timeline()


def _current() -> tuple[Movie, list[Timed]]:
    assert _loaded
    return _loaded


def _thumbs(job: tuple[list[float], float]) -> list[Array]:
    movie, timeline = _current()
    times, scale = job
    return [shot(movie, timeline, sec, scale) for sec in times]


def _stills(movie: Movie, timeline: list[Timed], times: Sequence[float]) -> list[Path]:
    return [_save(shot(movie, timeline, sec), movie.build / f"still-{sec:07.2f}.png") for sec in times]


def _sheets(
    movie: Movie, timeline: list[Timed], every: float, start: float = 0.0, end: float | None = None
) -> list[Path]:
    columns, rows, scale = 4, 5, 0.25
    length = _length(timeline)
    times = [float(t) for t in np.arange(start, length if end is None else min(end, length), every)]
    if not times:
        raise ValueError(f"no frames between {start} and {end} s; the movie is {length:.1f} s long")
    size = columns * rows
    jobs = [(times[i : i + size], scale) for i in range(0, len(times), size)]
    paths = []
    with ProcessPoolExecutor(min(len(jobs), 12, os.cpu_count() or 4), initializer=_load, initargs=(movie,)) as pool:
        for i, shots in enumerate(pool.map(_thumbs, jobs)):
            shots += [np.zeros_like(shots[0]) for _ in range(-len(shots) % columns)]
            for s in shots:
                s[-3:] = s[:, -3:] = 120
            lines = [np.hstack(shots[j : j + columns]) for j in range(0, len(shots), columns)]
            paths.append(_save(np.vstack(lines).copy(), movie.build / f"sheet-{i:02}.png"))
    return paths


def _part(job: tuple[int, int, Path]) -> None:
    first, last, path = job
    movie, timeline = _current()
    pixels, _surface_alive, c = _surface(movie.theme)
    cmd = f"ffmpeg -v error -y -f rawvideo -pix_fmt bgra -s {T.W}x{T.H} -r {T.FPS} -i -"
    cmd += " -vf scale=out_color_matrix=bt709:out_range=tv,format=yuv420p -c:v libx264"
    cmd += " -preset medium -crf 19 -tune animation -threads 2"
    cmd += " -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv"
    with subprocess.Popen([*cmd.split(), str(path)], stdin=subprocess.PIPE) as ff:
        assert ff.stdin
        for i in range(first, last):
            paint(c, timeline, i / T.FPS, movie.terms)
            ff.stdin.write(pixels.data)
    if ff.returncode:
        raise RuntimeError(f"ffmpeg failed on {path}")


# ---- the MP4 ----
def _mix(timeline: list[Timed], path: Path, frames: int) -> None:
    total = np.zeros((frames * T.SR // T.FPS, 2))
    for scene in timeline:
        for at, sound in scene.audio:
            i = round((scene.start + at) * T.SR)
            sound = sound if sound.ndim == 2 else np.repeat(sound[:, None], 2, 1)
            total[i : i + len(sound)] += sound[: len(total) - i]
    peak = np.abs(total).max()
    if peak > 0:
        total *= 0.89 / peak  # the loudest point goes to -1 dB
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, T.SR, 0, "NONE", ""))
        f.writeframes((total * 32767).astype("<i2").tobytes())


def _chapters(movie: Movie, timeline: list[Timed]) -> str:
    def escape(s: str) -> str:
        return re.sub(r"([=;#\\\n])", r"\\\1", s)

    meta = [";FFMETADATA1", f"title={escape(movie.title)}"]
    for x in timeline:
        a, b = round(x.start * 1000), round((x.start + x.length) * 1000)
        meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={a}", f"END={b}", f"title={escape(x.scene.title)}"]
    return "\n".join(meta) + "\n"


def _render(movie: Movie, timeline: list[Timed]) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found: install it and add it to PATH")
    frames = round(_length(timeline) * T.FPS)
    parts = movie.build / "parts"
    parts.mkdir(exist_ok=True)
    _mix(timeline, movie.build / "audio.wav", frames)
    step = 10 * T.FPS
    jobs = [(a, min(a + step, frames), parts / f"{i:04}.mp4") for i, a in enumerate(range(0, frames, step))]
    workers = min(len(jobs), max(1, (os.cpu_count() or 4) // 2))
    with ProcessPoolExecutor(workers, initializer=_load, initargs=(movie,)) as pool:
        for i, _ in enumerate(pool.map(_part, jobs), 1):
            print(f"\rdrawing {i}/{len(jobs)}", end="", flush=True)
    print()
    listed = "".join(f"file 'parts/{path.name}'\n" for *_, path in jobs)
    (movie.build / "parts.txt").write_text(listed, encoding="utf8")
    (movie.build / "chapters.txt").write_text(_chapters(movie, timeline), encoding="utf8")
    movie.output.parent.mkdir(parents=True, exist_ok=True)
    cmd = "ffmpeg -v error -y -f concat -safe 0 -i parts.txt -i audio.wav -i chapters.txt"
    cmd += " -map 0:v -map 1:a -map_metadata 2 -map_chapters 2 -c:v copy -c:a aac -b:a 224k"
    cmd += " -movflags +faststart"
    subprocess.run([*cmd.split(), str(movie.output)], cwd=movie.build, check=True)
    return movie.output
