"""Narration. A voice returns the sound of a sentence and the times at which given characters are spoken.

The environment variable ARCHMOVIE_VOICE overrides the voice of a movie:

    voicevox:30        VOICEVOX; the number is a speaker (style) id
    aivis:888753760    AivisSpeech, which has the same API
    silent             no engine: silence of about the right length, for drafts
"""

import hashlib
import io
import json
import os
import re
import wave
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NamedTuple, Protocol
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import numpy.typing as npt

from .theme import SR

type Array = npt.NDArray[Any]

VERSION = 4  # part of the cache key: raise it when the processing below changes

KANJI = "[一-龥々]"

# Words that Japanese engines misread, and how to read them. Add your own with Movie(readings=[*READINGS, ...]).
READINGS: list[tuple[str, str]] = [
    (f"(?<!{KANJI})音(?!{KANJI})", "おと"),  # read as おん
    ("(?<=[きぎしじちにびみりえけせてねべめれ])方", "かた"),  # 動かし方, 決め方
    ("代わり", "かわり"),
    (f"(?<!{KANJI})値(?!{KANJI})", "あたい"),  # read as ね
]


class Speech(NamedTuple):
    audio: Array  # mono
    rate: int
    times: list[float]  # when each asked position starts, in seconds


class Voice(Protocol):
    """Implement this to use another engine."""

    @property
    def key(self) -> tuple[str, ...]:
        """Identifies the voice and its settings in the cache."""
        ...

    def synthesize(self, text: str, positions: Sequence[int]) -> Speech:
        """Speak text, and say when the characters at positions (0 < i < len(text), ascending) start."""
        ...


class Voicevox:
    """VOICEVOX, or an engine with the same API. It must be running while new sentences are made."""

    def __init__(self, speaker: int | str = 30, url: str = "http://127.0.0.1:50021", name: str = "voicevox") -> None:
        self.speaker, self.url, self.name = str(speaker), url, name

    @property
    def key(self) -> tuple[str, ...]:
        return self.name, self.speaker

    def _call(self, path: str, body: Any = None, **params: str) -> bytes:
        request = Request(
            f"{self.url}/{path}?{urlencode(params)}",
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as reply:
                data: bytes = reply.read()
                return data
        except OSError as e:
            hint = "start it, or set ARCHMOVIE_VOICE=silent for a draft without sound"
            raise RuntimeError(f"cannot reach {self.name} at {self.url} ({e}): {hint}") from e

    def _query(self, text: str) -> Any:
        return json.loads(self._call("audio_query", text=text, speaker=self.speaker))

    def synthesize(self, text: str, positions: Sequence[int]) -> Speech:
        whole = self._query(text)
        pcm, rate = _decode(self._call("synthesis", whole, speaker=self.speaker))
        each = _mora_lengths(whole)
        if each.sum() <= 0:  # the engine returns no lengths: take them as equal
            each = np.ones(len(each))
        head, tail = whole.get("prePhonemeLength", 0.1), whole.get("postPhonemeLength", 0.1)
        scale = (len(pcm) / rate - head - tail) / each.sum()
        starts = head + np.r_[0, np.cumsum(each)] * scale
        # A position is found from the number of morae in the text before it.
        before = [text[:i] for i in positions]
        counts = [len(_mora_lengths(self._query(s))) if s.strip("、。？！ ") else 0 for s in before]
        return Speech(pcm, rate, [float(starts[min(n, len(each))]) for n in counts])


class Silent:
    """Silence of about the right length, chars_per_second fast."""

    def __init__(self, chars_per_second: float = 8.0) -> None:
        self.speed = chars_per_second

    @property
    def key(self) -> tuple[str, ...]:
        return "silent", str(self.speed)

    def synthesize(self, text: str, positions: Sequence[int]) -> Speech:
        return Speech(np.zeros(round(max(1, len(text)) / self.speed * SR)), SR, [i / self.speed for i in positions])


def parse_voice(spec: str) -> Voice:
    """The voice written as "voicevox:ID", "aivis:ID" or "silent"."""
    kind, _, speaker = spec.partition(":")
    if kind == "silent":
        return Silent()
    if kind == "voicevox":
        return Voicevox(speaker or 30)
    if kind == "aivis" and speaker:
        return Voicevox(speaker, "http://127.0.0.1:10101", "aivis")
    raise ValueError(f'unknown voice {spec!r}: use "voicevox:ID", "aivis:ID" or "silent"')


def _decode(raw: bytes) -> tuple[Array, int]:
    with wave.open(io.BytesIO(raw)) as f:
        rate, channels = f.getframerate(), f.getnchannels()
        pcm = np.frombuffer(f.readframes(f.getnframes()), "<i2") / 32768
    return pcm.reshape(-1, channels).mean(1), rate


def _mora_lengths(query: Any) -> Array:
    """The length of each mora. A pause after a phrase counts as one."""
    lengths: list[float] = []
    for phrase in query["accent_phrases"]:
        pause = phrase.get("pause_mora")
        for mora in phrase["moras"] + ([pause] if pause else []):
            lengths.append((mora.get("consonant_length") or 0) + mora["vowel_length"])
    return np.array(lengths)


def _resample(x: Array, rate: int) -> Array:
    if rate == SR:
        return x
    n = round(len(x) * SR / rate)
    spectrum = np.fft.rfft(x)
    full = np.zeros(n // 2 + 1, complex)
    kept = min(len(spectrum), len(full))
    full[:kept] = spectrum[:kept]
    y: Array = np.fft.irfft(full, n) * n / len(x)
    return y


def _polish(x: Array) -> Array:
    """Remove low rumble and bring every sentence to the same loudness."""
    freq = np.fft.rfftfreq(len(x), 1 / SR)
    cut = 1 + (75 / np.maximum(freq, 1)) ** 4
    x = np.fft.irfft(np.fft.rfft(x) / cut, len(x))
    voiced = x[np.abs(x) > 0.02 * np.abs(x).max()]
    x = x * 0.1 / np.sqrt(np.mean(voiced**2))
    return 0.7 * np.tanh(x / 0.7)


def speak(text: str, positions: list[int], voice: Voice, cache: Path) -> tuple[Array, Array]:
    """(sound at 48 kHz, when each character of positions starts). Kept in cache and reused."""
    key = hashlib.sha256(repr((VERSION, *voice.key, text, positions)).encode()).hexdigest()[:20]
    path = cache / f"{key}.npz"
    if not path.exists():
        pcm, rate, starts = voice.synthesize(text, positions)
        audio = _resample(pcm, rate)
        times: Array = np.array(starts, float)
        if audio.any():
            audio = _polish(audio)
            loud = np.flatnonzero(np.abs(audio) > 0.004)
            head = max(0, int(loud[0]) - 960)
            audio = audio[head : loud[-1] + 2400]
            times = np.maximum(0, times - head / SR)
        cache.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}.npz")
        np.savez(part, audio=audio.astype("f4"), times=times)
        part.replace(path)
    with np.load(path) as saved:
        return saved["audio"], saved["times"]


def add_readings(text: str, readings: Sequence[tuple[str, str]]) -> str:
    """Rewrite the words of readings as [shown|spoken]. Places that already have a reading stay as they are."""
    parts = re.split(r"(\[[^\]]*\])", text)
    for i in range(0, len(parts), 2):
        for word, reading in readings:
            parts[i] = re.sub(word, lambda m, r=reading: f"[{m[0]}|{r}]", parts[i])
    # In hiragana, はち is taken for the particle は and read as わち.
    parts[1::2] = [part.replace("はち", "ハチ") for part in parts[1::2]]
    return "".join(parts)
