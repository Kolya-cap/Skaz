import re
from collections.abc import Callable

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
