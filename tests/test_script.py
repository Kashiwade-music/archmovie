from pathlib import Path

import numpy as np
import pytest

from archmovie import READINGS, Play, Say, Scene, Silent, Wait
from archmovie.script import lay_out, parse, split_caption
from archmovie.speech import add_readings
from archmovie.theme import SR


def scene(*script: Say | Play | Wait) -> Scene:
    s = Scene()
    s.script = script
    return s


def test_parse_separates_caption_speech_and_marks() -> None:
    shown, spoken, marks, where = parse("It is {n}[1.2|one point two] m.")
    assert shown == "It is 1.2 m."
    assert spoken == "It is one point two m."
    assert marks == [("n", 6)]
    assert len(where) == len(shown)
    assert where[shown.index("1.2")] == 6
    assert spoken[where[shown.index(" m.")] :] == " m."


def test_readings_leave_compounds_and_given_readings_alone() -> None:
    assert add_readings("音と音楽", READINGS) == "[音|おと]と音楽"
    assert add_readings("[音|ね]の値", READINGS) == "[音|ね]の[値|あたい]"
    assert add_readings("[8|はち]", ()) == "[8|ハチ]"
    assert add_readings("辛口", [*READINGS, ("辛口", "からくち")]) == "[辛口|からくち]"


def test_split_caption_prefers_sentence_ends() -> None:
    assert split_caption("短い。", 30) == ["短い。"]
    assert split_caption("あいう。かきくけこ、さしすせそ。", 10) == ["あいう。", "かきくけこ、", "さしすせそ。"]
    assert split_caption("One two. Three four five", 16) == ["One two.", " Three four five"]
    assert "".join(split_caption("no punctuation at all in this one", 15)) == "no punctuation at all in this one"
    assert split_caption("It is 1.25 m, or so.", 15)[0] == "It is 1.25 m,"
    with pytest.raises(ValueError, match="add a comma"):
        split_caption("あ" * 31, 30)


def test_lay_out_places_marks_captions_and_sounds(tmp_path: Path) -> None:
    script = [
        Say("ab{b}cd", gap=0.5),
        Wait(1.0, mark="w"),
        Play("beep", mark="a", gap=0.25),
        Say("{last}x", gap=0.0),
    ]
    clips = {"beep": np.ones(SR // 2)}
    timed = lay_out(scene(*script), 10.0, clips, Silent(4), tmp_path, lead=1.0, tail=2.0)
    assert timed.start == 10.0
    assert timed.marks == pytest.approx({"b": 1.5, "w": 2.5, "a": 3.5, "a.end": 4.0, "last": 4.25})
    assert timed.length == pytest.approx(4.25 + 0.25 + 2.0)
    assert [c.text for c in timed.captions] == ["abcd", "x"]
    assert [t for t, _ in timed.audio] == pytest.approx([1.0, 3.5, 4.25])


def test_split_captions_start_when_they_are_spoken(tmp_path: Path) -> None:
    timed = lay_out(scene(Say("あいう、かきく。")), 0, {}, Silent(4), tmp_path, caption_chars=5, lead=0)
    assert [(c.start, c.text) for c in timed.captions] == [(0.0, "あいう、"), (1.0, "かきく。")]
    assert timed.captions[0].end == timed.captions[1].start


def test_script_mistakes_are_named(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="mark a is used twice"):
        lay_out(scene(Wait(1, mark="a"), Wait(1, mark="a")), 0, {}, Silent(), tmp_path)
    with pytest.raises(KeyError, match="no sound 'x'"):
        lay_out(scene(Play("x", mark="a")), 0, {}, Silent(), tmp_path)
