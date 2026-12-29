"""Small helpers for the sounds a Play plays. Sounds are float arrays at SR (48 kHz), mono or (samples, 2)."""

from collections.abc import Callable
from typing import Any

import numpy as np
import numpy.typing as npt

from .theme import SR

type Sound = npt.NDArray[Any]


def rms(x: Sound) -> float:
    return float(np.sqrt(np.mean(np.square(x))))


def fade(x: Sound, head: float = 0.004, tail: float = 0.04) -> Sound:
    """Fade both ends (seconds), so the sound starts and stops without a click."""
    x = np.array(x, float)
    a, b = min(int(head * SR), len(x)), min(int(tail * SR), len(x))
    shape = (-1,) + (1,) * (x.ndim - 1)
    x[:a] *= np.linspace(0, 1, a).reshape(shape)
    x[len(x) - b :] *= np.linspace(1, 0, b).reshape(shape)
    return x


def shape(x: Sound, curve: Callable[[Sound], Sound]) -> Sound:
    """Multiply the spectrum of a mono sound by curve(frequencies in Hz)."""
    freq = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) * curve(freq), len(x))
