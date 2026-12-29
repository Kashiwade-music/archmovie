import io
import json
import threading
import wave
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pytest

from archmovie import Silent, Voicevox
from archmovie.speech import parse_voice, speak
from archmovie.theme import SR

RATE, MORA = 24000, 0.1


class Engine(BaseHTTPRequestHandler):
    """Answers like VOICEVOX. Every character is one mora of 0.1 s."""

    calls = 0

    def do_POST(self) -> None:
        type(self).calls += 1
        url = urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if url.path == "/audio_query":
            text = parse_qs(url.query)["text"][0]
            moras = [{"consonant_length": None, "vowel_length": MORA} for _ in text]
            data = json.dumps(
                {
                    "accent_phrases": [{"moras": moras, "pause_mora": None}],
                    "prePhonemeLength": 0.1,
                    "postPhonemeLength": 0.1,
                }
            ).encode()
        else:
            n = round((0.2 + MORA * len(json.loads(body)["accent_phrases"][0]["moras"])) * RATE)
            t = np.arange(n) / RATE
            pcm = 0.5 * np.sin(2 * np.pi * 440 * t) * ((t >= 0.1) & (t < t[-1] - 0.1))
            out = io.BytesIO()
            with wave.open(out, "wb") as f:
                f.setparams((1, 2, RATE, 0, "NONE", ""))
                f.writeframes((pcm * 32767).astype("<i2").tobytes())
            data = out.getvalue()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def url() -> Iterator[str]:
    Engine.calls = 0
    server = HTTPServer(("127.0.0.1", 0), Engine)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_voicevox_times_follow_the_morae(url: str, tmp_path: Path) -> None:
    voice = Voicevox(1, url)
    audio, times = speak("あいうえおかきくけこ", [2, 5], voice, tmp_path)
    # Silence is trimmed to 960 samples before the first sound, so speech starts at 0.02 s.
    assert times == pytest.approx([0.22, 0.52], abs=0.01)
    assert len(audio) / SR == pytest.approx(0.02 + 1.0 + 0.05, abs=0.01)
    calls = Engine.calls
    again, _ = speak("あいうえおかきくけこ", [2, 5], voice, tmp_path)
    assert Engine.calls == calls  # from the cache
    assert np.array_equal(audio, again)
    speak("あいうえおかきくけこ", [2, 5], Voicevox(2, url), tmp_path)
    assert Engine.calls > calls  # another speaker is another sound


def test_an_engine_that_is_not_running_is_explained(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="cannot reach voicevox"):
        speak("あ", [], Voicevox(url="http://127.0.0.1:9"), tmp_path)


def test_silent_voice(tmp_path: Path) -> None:
    audio, times = speak("abcdefgh", [4], Silent(8), tmp_path)
    assert len(audio) == SR and not audio.any()
    assert times.tolist() == [0.5]


def test_parse_voice() -> None:
    assert parse_voice("voicevox:3").key == ("voicevox", "3")
    assert parse_voice("aivis:42").key == ("aivis", "42")
    assert parse_voice("silent").key[0] == "silent"
    with pytest.raises(ValueError, match="unknown voice"):
        parse_voice("robot")
