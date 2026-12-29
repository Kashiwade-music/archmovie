import numpy as np
import pytest

from archmovie import Camera, Clock, Flow, cut, lerp, mix
from archmovie.audio import fade, rms, shape
from archmovie.camera import WHOLE
from archmovie.theme import MIDDLE, SR, W


def test_clock() -> None:
    k = Clock(2.0, {"a": 1.0, "a.end": 3.0, "b": 5.0}, 9.0)
    assert k.since("a") == 1.0
    assert k.p("a", 1.0) == 1.0
    assert k.p("a", 2.0) == 0.5
    assert k.p("b") == 0.0
    assert k.between("a", "b") == 1.0
    assert k.playing("a") == 1.0
    assert Clock(3.0, k.marks, 9.0).playing("a") is None
    with pytest.raises(KeyError, match=r"no mark \{c\}"):
        k.at("c")


def test_lerp_and_mix() -> None:
    assert lerp(2, 4, 0.5) == 3
    assert lerp(np.zeros(2), np.ones(2), 0.25).tolist() == [0.25, 0.25]
    assert mix("#000000", "#FF8000", 1) == "#FF8000"
    assert mix("#000000", "#FF8000", 0.5) == "#804000"


def test_camera_centres_the_region_and_limits_the_zoom() -> None:
    camera = Camera(("a", (100, 200, 200, 100)), ("b", None), cut("c", lambda k: (0, 0, W, 5000)))
    marks = {"a": 1.0, "b": 10.0, "c": 20.0}
    assert camera.pose(Clock(0, marks, 30)) == WHOLE
    assert camera.pose(Clock(5, marks, 30)) == pytest.approx((200, 250, 1.9))
    assert camera.pose(Clock(15, marks, 30)) == pytest.approx((W / 2, MIDDLE, 1.0))
    assert camera.pose(Clock(20, marks, 30)) == pytest.approx((W / 2, 2500, 1.0))


def test_flow_checks_its_steps() -> None:
    step = ("name", "note", "mark")
    with pytest.raises(ValueError, match="at least two"):
        Flow(step, name="x")
    with pytest.raises(ValueError, match="1 notes for 2 steps"):
        Flow(step, step, name="x", recap=("r", [("r1", "note")]))


def test_audio_helpers() -> None:
    tone = np.sin(2 * np.pi * 1000 * np.arange(SR) / SR)
    assert rms(tone) == pytest.approx(2**-0.5, abs=1e-3)
    assert rms(shape(tone, lambda f: (f < 500) * 1.0)) < 1e-6
    for x in (np.ones(SR), np.ones((SR, 2)), np.ones(10)):
        y = fade(x)
        assert y.shape == x.shape
        assert not y[0].any() and not y[-1].any()
    assert fade(np.ones(SR))[SR // 2] == 1
