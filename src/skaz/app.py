"""Skaz: press the Hotkey, speak, get the Transcript on the clipboard.

Prototype without a menu bar or Widget: it runs in the terminal.
"""

import argparse
import os
import queue
import signal
import sys
import threading

import numpy as np
import numpy.typing as npt
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication

from skaz.dictation import Dictation

SAMPLE_RATE = 16_000
SPEECH_MODEL = "mlx-community/whisper-large-v3-turbo"
MIN_SECONDS = 0.3

Audio = npt.NDArray[np.float32]


class Recorder:
    """Captures the microphone between start() and stop()."""

    def __init__(self) -> None:
        self._chunks: list[Audio] = []
        self._stream: object = None

    def start(self) -> None:
        import sounddevice as sd

        self._chunks = []
        stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=lambda data, *_: self._chunks.append(data[:, 0].copy()),
        )
        stream.start()
        self._stream = stream

    def stop(self) -> Audio:
        stream, self._stream = self._stream, None
        stream.stop()  # type: ignore[attr-defined]
        stream.close()  # type: ignore[attr-defined]
        if not self._chunks:
            return np.zeros(0, np.float32)
        return np.concatenate(self._chunks)


class Transcripts(QObject):
    """Hands Transcripts from the worker thread to the main thread."""

    ready = Signal(str)


def speech_model_path() -> str:
    from huggingface_hub import snapshot_download

    # Use the downloaded copy without going online (ADR 0002).
    try:
        return snapshot_download(SPEECH_MODEL, local_files_only=True)
    except FileNotFoundError:
        print("Downloading the Speech model, about 1.6 GB, only once...")
        return snapshot_download(SPEECH_MODEL)


def transcribe_forever(jobs: "queue.Queue[Audio]", out: Transcripts) -> None:
    # MLX arrays belong to the thread that made them, so loading and
    # Transcription share this one thread.
    import mlx_whisper

    print("Loading the Speech model...")
    model = speech_model_path()
    silence = np.zeros(SAMPLE_RATE, np.float32)
    mlx_whisper.transcribe(silence, path_or_hf_repo=model)
    print("Ready.")
    while True:
        audio = jobs.get()
        result = mlx_whisper.transcribe(audio, path_or_hf_repo=model)
        out.ready.emit(str(result["text"]).strip())


def copy_to_clipboard(text: str) -> None:
    if not text:
        print("Nothing recognized.")
        return
    QGuiApplication.clipboard().setText(text)
    # Never print the Transcript itself (AGENTS.md).
    print(f"Copied {len(text)} characters to the clipboard.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="skaz", description=__doc__)
    parser.add_argument(
        "--hold",
        action="store_true",
        help="Hold mode: record while the Hotkey is held down",
    )
    hold = parser.parse_args().hold
    if sys.platform != "darwin":
        raise SystemExit("For now Skaz runs on macOS only.")

    from skaz import hotkey_macos as hotkey

    # Network is used only to download the Speech model (ADR 0002).
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    # Let Ctrl+C in the terminal quit the Qt event loop.
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QGuiApplication(sys.argv)

    transcripts = Transcripts()
    transcripts.ready.connect(
        copy_to_clipboard, Qt.ConnectionType.QueuedConnection
    )
    jobs: queue.Queue[Audio] = queue.Queue()
    threading.Thread(
        target=transcribe_forever, args=(jobs, transcripts), daemon=True
    ).start()

    recorder = Recorder()
    unregister_escape = None

    def start() -> None:
        nonlocal unregister_escape
        recorder.start()
        # Esc is ours only while recording, so other apps keep it.
        unregister_escape = hotkey.register(
            hotkey.ESCAPE, 0, dictation.escape, lambda: None
        )
        print("Listening...")

    def finish() -> Audio:
        if unregister_escape:
            unregister_escape()
        return recorder.stop()

    def stop() -> None:
        audio = finish()
        if len(audio) < MIN_SECONDS * SAMPLE_RATE:
            print("Too short, nothing to transcribe.")
            return
        print(f"Transcribing {len(audio) / SAMPLE_RATE:.1f} s...")
        jobs.put(audio)

    def cancel() -> None:
        finish()
        print("Cancelled.")

    dictation = Dictation(hold, start, stop, cancel)
    hotkey.register(
        hotkey.SPACE,
        hotkey.OPTION | hotkey.SHIFT,
        dictation.press,
        dictation.release,
    )
    how = "hold it while you speak" if hold else "press again to stop"
    print(f"Hotkey: Option+Shift+Space, {how}. Esc cancels. Ctrl+C quits.")
    app.exec()
