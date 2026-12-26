"""Recording from the microphone."""

import threading
from typing import Any

import numpy as np

from skaz.dictation import Audio

SAMPLE_RATE = 16_000


def microphones() -> tuple[str, dict[str, int]]:
    """The system's default input and every input by name, re-read now."""
    import sounddevice as sd

    # PortAudio lists devices once at start. Re-reading (5 ms) follows
    # microphones plugged in or picked in system settings since then.
    sd._terminate()
    sd._initialize()
    inputs = {
        str(d["name"]): int(d["index"])
        for d in sd.query_devices()
        if d["max_input_channels"] > 0
    }
    try:
        default = str(sd.query_devices(kind="input")["name"])
    except (sd.PortAudioError, ValueError):
        default = ""
    return default, inputs


class Recorder:
    """Captures the microphone between start() and stop()."""

    def __init__(self) -> None:
        self._chunks: list[Audio] = []
        self._stream: Any = None
        self._ending = threading.Event()  # asks the audio thread to stop
        self._ended = threading.Event()  # it has stopped
        self.microphone = ""
        self.level = 0.0  # loudness of the latest audio block, RMS

    def _capture(self, data: Audio, *_: object) -> None:
        import sounddevice as sd

        self._chunks.append(data[:, 0].copy())
        self.level = float(np.sqrt((data**2).mean()))
        if self._ending.is_set():
            raise sd.CallbackStop

    def start(self, choice: str) -> None:
        """Record from the chosen microphone, or the system's default when
        the choice is empty or not connected."""
        import sounddevice as sd

        self._chunks = []
        self.level = 0.0
        self._ending.clear()
        self._ended.clear()
        default, inputs = microphones()
        self.microphone = choice if choice in inputs else default
        stream = sd.InputStream(
            device=inputs.get(self.microphone),
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=self._capture,
            finished_callback=self._ended.set,
        )
        stream.start()
        self._stream = stream

    def stop(self) -> Audio:
        """Stop from the audio thread, which takes about 0.1 s.

        Calling stream.stop() here can hang forever: PortAudio before
        October 2026 deadlocks with its own audio thread.
        """
        stream, self._stream = self._stream, None
        self._ending.set()
        if self._ended.wait(1):
            stream.close()
        else:  # the microphone was unplugged: do not risk hanging
            threading.Thread(target=stream.close, daemon=True).start()
        return self.so_far()

    def so_far(self) -> Audio:
        # Copy the list: the audio thread may append to it meanwhile.
        return np.concatenate([np.zeros(0, np.float32), *self._chunks])
