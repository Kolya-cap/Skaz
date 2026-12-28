import re
from collections.abc import Callable
from itertools import pairwise

import numpy as np
import numpy.typing as npt

# Loudest 100 ms of a Recording below this is silence. Measured: room noise
# up to 0.003, quiet speech on a built-in mic 0.008, headset speech 0.04+.
SILENCE = 0.005
FRAME = 1600  # 100 ms at 16 kHz


Audio = npt.NDArray[np.float32]


def loudness(audio: Audio) -> Audio:
    """RMS of every full 100 ms of audio."""
    frames = audio[: len(audio) // FRAME * FRAME].reshape(-1, FRAME)
    return np.sqrt((frames**2).mean(axis=1))


def is_silent(audio: Audio) -> bool:
    """Whisper invents text such as "Thank you." on silence, so skip it."""
    return bool(loudness(audio).max(initial=0.0) < SILENCE)


def has_voice(audio: Audio) -> bool:
    """Whether someone speaks aloud, however quietly.

    A voice repeats itself at its pitch, 70 to 400 times a second. Noise,
    key clicks and breath do not, and neither does whispering.
    """
    size, step, rate = 800, 320, 10 * FRAME  # 50 ms windows every 20 ms
    if len(audio) < size:
        return False
    windows = np.lib.stride_tricks.sliding_window_view(audio, size)[::step]
    loud = np.sqrt((windows**2).mean(axis=1)) >= 0.003
    shape = np.hanning(size)
    power = np.abs(np.fft.rfft(windows * shape, 2048)) ** 2
    hertz = np.fft.rfftfreq(2048, 1 / rate)
    power[:, (hertz < 80) | (hertz > 1200)] = 0
    # How much the sound resembles itself a moment later, 1 at most. The
    # window fades out at its ends, so compare with the window alone.
    alike = np.fft.irfft(power)
    fade = np.fft.irfft(np.abs(np.fft.rfft(shape, 2048)) ** 2)
    pitch = slice(rate // 400, rate // 70)
    best = (alike[:, pitch] / fade[pitch]).max(axis=1) * fade[0]
    voiced = loud & (best > 0.8 * alike[:, 0])
    # Measured in a row: noise 1, one short word 6, a sentence 11 and more.
    return bool(np.convolve(voiced, np.ones(4), "valid").max(initial=0) == 4)


def without_inventions(text: str, audio: Audio) -> str:
    """Whisper writes "Thank you." or "Subtitles by ..." when nobody speaks.

    It is as sure of that as of real text. But it is a few words at most, so
    whispering a sentence still works.
    """
    words = {w.strip(".,!?…-").lower() for w in text.split()}
    return text if len(words) >= 4 or has_voice(audio) else ""


def far_stretches(audio: Audio) -> tuple[list[tuple[int, int]], float]:
    """Where everyone is clearly quieter than the user, for 2 s or more.

    That may be people nearby or the user leaning back, so the caller has to
    find out. Also returns the loudness from which on it is the user.
    """
    levels = loudness(audio)
    if len(levels) < 20:
        return [], 0.0
    # Averaged over 0.5 s: a single loud word at the next table is not enough.
    levels = np.sqrt(np.convolve(levels**2, np.ones(5) / 5, "same"))
    limit = float(np.percentile(levels, 95)) / 2
    margin = 7  # frames around the user's voice that stay with it
    near = np.flatnonzero(levels >= limit)
    edges = [-margin - 1, *near.tolist(), len(levels) + margin]
    stretches = []
    for before, after in pairwise(edges):
        start, end = before + margin + 1, after - margin
        if end - start >= 20:
            stop = end * FRAME if end < len(levels) else len(audio)
            stretches.append((start * FRAME, stop))
    return stretches, limit


def without(audio: Audio, stretches: list[tuple[int, int]]) -> Audio:
    """The audio with half a second of silence in place of each stretch."""
    parts, last = [], 0
    for start, end in stretches:
        parts += [audio[last:start], np.zeros(5 * FRAME, np.float32)]
        last = end
    return np.concatenate([*parts, audio[last:]])


def collapse_loops(text: str) -> str:
    """Whisper can get stuck and write one word or syllable up to its length
    limit. Eight or more repeats in a row become three."""

    def shorten(match: re.Match[str]) -> str:
        unit, rest = match.group(1), match.group(2)
        if not any(c.isalpha() for c in unit):
            return match.group(0)  # digits, such as 1 000 000, may be real
        # At the limit the last repeat is cut off: drop that piece.
        return unit * 3 + ("" if unit.startswith(rest) else rest)

    return re.sub(r"(.{2,40}?)\1{7,}(\S*)", shorten, text)


class Dictation:
    """Turns Hotkey presses and releases into Recording start and stop.

    In Toggle mode a press starts and the next press stops. In Hold mode
    the Recording lasts while the Hotkey is held down. Esc cancels.
    """

    def __init__(
        self,
        hold: bool,
        start: Callable[[], None],
        stop: Callable[[], None],
        cancel: Callable[[], None],
    ) -> None:
        self.hold = hold
        self.recording = False
        self._start, self._stop, self._cancel = start, stop, cancel

    def press(self) -> None:
        if not self.recording:
            self.recording = True
            self._start()
        elif not self.hold:
            self.recording = False
            self._stop()

    def release(self) -> None:
        if self.hold and self.recording:
            self.recording = False
            self._stop()

    def escape(self) -> None:
        if self.recording:
            self.recording = False
            self._cancel()

    def click(self) -> None:
        """The Widget was clicked: stop in either mode."""
        if self.recording:
            self.recording = False
            self._stop()
