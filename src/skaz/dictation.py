from collections.abc import Callable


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
