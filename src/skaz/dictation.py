from collections.abc import Callable

import numpy as np
import numpy.typing as npt

# Loudest 100 ms of a Recording below this is silence. Measured: room noise
# up to 0.003, quiet speech on a built-in mic 0.008, headset speech 0.04+.
SILENCE = 0.005
FRAME = 1600  # 100 ms at 16 kHz


def is_silent(audio: npt.NDArray[np.float32]) -> bool:
    """Whisper invents text such as "Thank you." on silence, so skip it."""
    frames = audio[: len(audio) // FRAME * FRAME].reshape(-1, FRAME)
    if not len(frames):
        return True
    return bool(np.sqrt((frames**2).mean(axis=1)).max() < SILENCE)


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
