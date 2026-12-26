import sys
import threading
import types
from collections.abc import Callable
from typing import Any

import numpy as np
import pytest

from skaz.recorder import Recorder


class CallbackStop(Exception):  # noqa: N818
    pass


class FakeStream:
    """Delivers audio from its own thread, like PortAudio."""

    def __init__(
        self,
        callback: Callable[..., None],
        finished_callback: Callable[[], None],
        **_: Any,
    ) -> None:
        self._callback, self._finished = callback, finished_callback
        self.closed = False

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            while True:
                self._callback(np.full((160, 1), 0.1, np.float32))
        except CallbackStop:
            self._finished()

    def stop(self) -> None:
        raise AssertionError("stop() can deadlock in PortAudio")

    def close(self) -> None:
        self.closed = True


def test_recording_stops_from_the_audio_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake: Any = types.ModuleType("sounddevice")
    fake.CallbackStop, fake.InputStream = CallbackStop, FakeStream
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    monkeypatch.setattr("skaz.recorder.microphones", lambda: ("Mic", {}))
    recorder = Recorder()
    for _ in range(2):
        recorder.start("")
        stream = recorder._stream
        assert len(recorder.stop()) >= 160
        assert stream.closed
