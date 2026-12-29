import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

import archmovie as am
from archmovie import theme as T
from archmovie.canvas import find_font
from archmovie.movie import color_terms, shot
from archmovie.theme import Theme


def fonts_installed() -> bool:
    try:
        return all(find_font(str(name)) for name in Theme().fonts.values())
    except FileNotFoundError:
        return False


needs_fonts = pytest.mark.skipif(not fonts_installed(), reason="Noto Sans JP is not installed")
needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs FFmpeg")


class First(am.Scene):
    title = "a=b; first"
    script = [am.Say("Look {box}here.", gap=0.1)]
    camera = am.Camera(("box", (860, 420, 200, 200)))

    def draw(self, c: am.Canvas, k: am.Clock) -> None:
        c.rect(860, 420, 200, 200, T.RED, k.p("box", 0.1))


class Second(am.Scene):
    title = "second"
    script = [am.Say("{flow}Steps.", gap=0.1), am.Play("beep", mark="dock"), am.Wait(0.2, mark="b")]
    flow = am.Flow(("one", "note", "dock"), ("two", "two\nlines", "b"), name="Steps")

    def draw(self, c: am.Canvas, k: am.Clock) -> None:
        ax = am.Axes(260, 200, 1400, 600, (0, 1), (-1, 1))
        t = np.linspace(0, 1, T.SR)
        ax.wave(c, np.sin(2 * np.pi * 5 * t), T.SR)
        ax.plot(c, t[::100], t[::100], T.BLUE, upto=0.5)
        c.knob(960, 500, 80, 0.5)
        c.ping(960, 500, k.since("dock"))
        c.arrow(300, 300, 600, 600, T.TEAL)
        c.measure_line(300, 700, 900, 700, T.TEAL)
        c.equation([("1", T.INK, 0.5, (300, 300)), (" + 1", T.INK)], 960, 800)
        c.runs([("a", T.INK), ("b", T.RED)], 960, 850, align="center")


class Brief(am.Scene):
    """As little to draw as possible, to keep the render test short."""

    title = "a=b; brief"
    script = [am.Play("beep", mark="beep", gap=0)]

    def draw(self, c: am.Canvas, k: am.Clock) -> None:
        c.dot(960, 500)


class Last(Brief):
    title = "last"


def prepare(work: Path) -> None:
    runs = work / "runs.txt"
    runs.write_text(runs.read_text() + "x" if runs.exists() else "x")


def clips(work: Path) -> dict[str, np.ndarray]:
    return {"beep": np.full((T.SR // 4, 2), 0.25)}


def movie(root: Path, **options: object) -> am.Movie:
    settings = {"prepare": prepare, "clips": clips, "voice": am.Silent(20), "terms": {"here": T.RED}} | options
    return am.Movie("demo", "A demo", [First, Second], root, **settings)  # type: ignore[arg-type]


def test_terms_match_whole_words() -> None:
    assert color_terms("cat, category", {"cat": "#1"}) == [("cat", "#1"), (", category", None)]
    assert color_terms("線と直線", {"線": "#1"}) == [("線", "#1"), ("と直線", None)]
    assert color_terms("黒い線と線", {"線": "#1", "黒い線": "#2"}) == [("黒い線", "#2"), ("と", None), ("線", "#1")]
    assert color_terms("1+1", {"1+1": "#1"}) == [("1+1", "#1")]
    assert color_terms("plain", {}) == [("plain", None)]


def test_a_movie_needs_scenes(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least one scene"):
        am.Movie("x", "x", [], tmp_path)


@needs_fonts
def test_a_frame_depends_on_its_time_alone(tmp_path: Path) -> None:
    m = movie(tmp_path)
    m.ready()
    timeline = m.timeline()
    late = timeline[0].marks["box"] + 0.5
    a = shot(m, timeline, late)
    for sec in np.arange(0, timeline[-1].start + timeline[-1].length, 0.5):
        shot(m, timeline, float(sec), 0.1)
    assert np.array_equal(a, shot(m, timeline, late))
    assert a.shape == (1080, 1920, 4)
    assert a[540, 960].tolist() == [0x3A, 0x1E, 0xC8, 0xFF]  # the red box, in the middle of the screen


@needs_fonts
def test_theme_colours_the_background(tmp_path: Path) -> None:
    m = movie(tmp_path, theme=am.Theme(bg="#102030"))
    m.ready()
    assert shot(m, m.timeline(), 0.0)[5, 5].tolist() == [0x30, 0x20, 0x10, 0xFF]


@needs_fonts
def test_command_line_stills_and_sheet(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    m = movie(tmp_path)
    m.main(["--still", "0.5"])
    m.main(["--sheet", "0.5", "--range", "0", "1.5", "--fresh"])
    out = capsys.readouterr().out
    assert "a=b; first" in out and "end" in out
    assert (m.build / "still-0000.50.png").exists()
    assert (m.build / "sheet-00.png").exists()
    assert (m.build / "runs.txt").read_text() == "xx"  # once, and once more for --fresh


@needs_fonts
@needs_ffmpeg
def test_render_writes_video_audio_and_chapters(tmp_path: Path) -> None:
    m = am.Movie("demo", "A demo", [Brief, Last], tmp_path, clips=clips)
    path = m.render()
    assert path == tmp_path / "movie" / "demo.mp4"
    cmd = ["ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format", "-show_chapters", str(path)]
    info = json.loads(subprocess.run(cmd, capture_output=True, check=True).stdout)
    video, audio, *_ = info["streams"]  # the chapters are a third stream
    assert (video["width"], video["height"], video["r_frame_rate"]) == (1920, 1080, "60/1")
    assert audio["codec_name"] == "aac"
    timeline = m.timeline()
    assert int(video["nb_frames"]) == round((timeline[-1].start + timeline[-1].length) * T.FPS)
    assert [c["tags"]["title"] for c in info["chapters"]] == ["a=b; brief", "last"]
    assert info["format"]["tags"]["title"] == "A demo"
