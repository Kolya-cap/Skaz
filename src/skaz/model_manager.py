"""Downloads, deletes and switches Speech models while Skaz runs."""

import queue
import threading
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, Signal

from skaz import engines, models
from skaz.dictation import Audio


@dataclass
class LiveSession:
    """Live text of one Dictation; the worker fills it in."""

    engine: engines.Engine | None = None
    text: engines.Live | None = None


@dataclass
class Load:
    key: str
    path: str


@dataclass
class Speech:
    audio: Audio
    language: str
    session: LiveSession | None = None  # None: the final Transcription


@dataclass
class State:
    kind: str  # absent, downloading, ready, loading or active
    fraction: float = 0.0
    error: str = ""


class ModelManager(QObject):
    changed = Signal(str)  # key of the model whose state changed
    ready = Signal(str, float)  # Transcript, seconds it took
    live = Signal(object)  # LiveSession with new text
    _progress = Signal(str, float)
    _downloaded = Signal(str, str)  # key, error
    _loaded = Signal(str, str)  # key, error

    def __init__(self) -> None:
        super().__init__()
        self.states = {
            key: State("ready" if models.find(model) else "absent")
            for key, model in models.CATALOG.items()
        }
        self.active = ""
        self._jobs: queue.Queue[Load | Speech] = queue.Queue()
        self._cancels: dict[str, threading.Event] = {}
        queued = Qt.ConnectionType.QueuedConnection
        self._progress.connect(self._on_progress, queued)
        self._downloaded.connect(self._on_downloaded, queued)
        self._loaded.connect(self._on_loaded, queued)
        threading.Thread(target=self._work, daemon=True).start()

    def usable(self) -> bool:
        """Whether a Dictation can start; loading only makes it wait."""
        return bool(self.active)

    def put(self, job: Speech) -> None:
        self._jobs.put(job)

    def use(self, key: str) -> None:
        path = models.find(models.CATALOG[key])
        if path is None:
            self._set(key, State("absent", error="The files are missing."))
            return
        if self.active:
            self._set(self.active, State("ready"))
        self.active = key
        self._set(key, State("loading"))
        self._jobs.put(Load(key, path))

    def download(self, key: str) -> None:
        cancel = self._cancels[key] = threading.Event()
        self._set(key, State("downloading"))
        threading.Thread(
            target=self._download, args=(key, cancel), daemon=True
        ).start()

    def cancel(self, key: str) -> None:
        self._cancels[key].set()

    def delete(self, key: str) -> None:
        if key != self.active:
            models.delete(models.CATALOG[key])
            self._set(key, State("absent"))

    def close(self) -> None:
        # A running download would otherwise keep Skaz from quitting.
        for cancel in self._cancels.values():
            cancel.set()

    def _set(self, key: str, state: State) -> None:
        self.states[key] = state
        self.changed.emit(key)

    def _on_progress(self, key: str, fraction: float) -> None:
        if self.states[key].kind == "downloading":
            self._set(key, State("downloading", fraction))

    def _on_downloaded(self, key: str, error: str) -> None:
        if models.find(models.CATALOG[key]) is None:
            self._set(key, State("absent", error=error))
            return
        self._set(key, State("ready"))
        if not self.active:  # the first model: start using it
            self.use(key)

    def _on_loaded(self, key: str, error: str) -> None:
        if key != self.active:
            return
        if error:
            self.active = ""
            self._set(key, State("ready", error=error))
        else:
            self._set(key, State("active"))

    def _download(self, key: str, cancel: threading.Event) -> None:
        shown = 0.0

        def progress(fraction: float) -> None:
            nonlocal shown
            if fraction - shown >= 0.01:
                shown = fraction
                self._progress.emit(key, fraction)

        error = ""
        try:
            models.download(models.CATALOG[key], progress, cancel.is_set)
        except models.DownloadCancelledError:
            pass
        except models.DiskFullError as problem:
            error = str(problem)
        except Exception as problem:  # network or server
            print(f"Download failed: {type(problem).__name__}")
            error = "Download failed. Check the internet and try again."
        self._downloaded.emit(key, error)

    def _work(self) -> None:
        # MLX arrays belong to the thread that made them, so loading and
        # Transcription share this one thread.
        engine: engines.Engine | None = None
        while True:
            job = self._jobs.get()
            if isinstance(job, Load):
                if engine:
                    engines.unload(engine)
                    engine = None
                print(f"Loading {models.CATALOG[job.key].name}...")
                try:
                    engine = engines.load(job.key, job.path)
                except Exception as problem:  # broken files, no memory
                    print("Could not load the Speech model.")
                    self._loaded.emit(job.key, f"Could not load: {problem}")
                    continue
                print("Ready.")
                self._loaded.emit(job.key, "")
            elif job.session:
                if engine:
                    if job.session.engine is not engine:
                        job.session.engine = engine
                        job.session.text = engine.live(job.language)
                    if job.session.text:
                        job.session.text.update(job.audio)
                self.live.emit(job.session)
            else:
                start = time.perf_counter()
                text = ""
                if engine:
                    text = engine.transcribe(job.audio, job.language)
                self.ready.emit(text, time.perf_counter() - start)
