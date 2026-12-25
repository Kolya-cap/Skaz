"""Skaz: press the Hotkey, speak, get the Transcript on the clipboard.

Lives in the menu bar and shows the Widget during a Dictation.
"""

import argparse
import math
import os
import queue
import signal
import sys
import threading
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

import numpy as np
from PySide6.QtCore import (
    QObject,
    QPointF,
    QSettings,
    QStandardPaths,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QActionGroup, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from skaz.dictation import Audio, Dictation, collapse_loops, is_silent
from skaz.history import History
from skaz.live import LiveText
from skaz.settings_window import SettingsWindow
from skaz.widget import Widget

SAMPLE_RATE = 16_000
SPEECH_MODEL = "mlx-community/whisper-large-v3-turbo"
MIN_SECONDS = 0.3
MODES = {"Press to start, press to stop": False, "Hold while speaking": True}
ON_OFF = {"On": True, "Off": False}
LANGUAGES = {"Detect automatically": "", "Russian": "ru", "English": "en"}

# Audio, Dictation language, and the Live text to update, if this is not
# the final Transcription.
Job = tuple[Audio, str, LiveText | None]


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
        self._stream: object = None
        self.microphone = ""
        self.level = 0.0  # loudness of the latest audio block, RMS

    def _capture(self, data: Audio, *_: object) -> None:
        self._chunks.append(data[:, 0].copy())
        self.level = float(np.sqrt((data**2).mean()))

    def start(self, choice: str) -> None:
        """Record from the chosen microphone, or the system's default when
        the choice is empty or not connected."""
        import sounddevice as sd

        self._chunks = []
        self.level = 0.0
        default, inputs = microphones()
        self.microphone = choice if choice in inputs else default
        stream = sd.InputStream(
            device=inputs.get(self.microphone),
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=self._capture,
        )
        stream.start()
        self._stream = stream

    def stop(self) -> Audio:
        stream, self._stream = self._stream, None
        stream.stop()  # type: ignore[attr-defined]
        stream.close()  # type: ignore[attr-defined]
        return self.so_far()

    def so_far(self) -> Audio:
        # Copy the list: the audio thread may append to it meanwhile.
        return np.concatenate([np.zeros(0, np.float32), *self._chunks])


class Transcripts(QObject):
    """Hands Transcripts from the worker thread to the main thread."""

    ready = Signal(str, float)
    live = Signal(object)


def speech_model_path() -> str:
    from huggingface_hub import snapshot_download

    # Use the downloaded copy without going online (ADR 0002).
    try:
        return snapshot_download(SPEECH_MODEL, local_files_only=True)
    except FileNotFoundError:
        print("Downloading the Speech model, about 1.6 GB, only once...")
        return snapshot_download(SPEECH_MODEL)


class QuickWhisper:
    """One greedy pass for Live text, up to 30 s of audio.

    About twice as fast as mlx_whisper.transcribe, which encodes the audio
    a second time to detect the language.
    """

    def __init__(self, model_path: str) -> None:
        self._path = model_path
        self.heard: set[str] = set()  # languages the user speaks

    def __call__(self, audio: Audio, language: str) -> str:
        import mlx.core as mx
        from mlx_whisper.audio import (
            N_FRAMES,
            N_SAMPLES,
            log_mel_spectrogram,
            pad_or_trim,
        )
        from mlx_whisper.decoding import DecodingOptions, decode
        from mlx_whisper.transcribe import ModelHolder

        model = ModelHolder.get_model(self._path, mx.float16)
        mel = log_mel_spectrogram(
            audio, n_mels=model.dims.n_mels, padding=N_SAMPLES
        )
        mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        features = model.encoder(mel[None])[0]
        if not language:
            _, odds = model.detect_language(features)
            # A word or two is too little to tell: Russian came out as
            # Portuguese. Choose among languages heard before.
            if len(audio) < 3 * SAMPLE_RATE and self.heard:
                language = max(self.heard, key=odds.get)
            else:
                language = max(odds, key=odds.get)
                if len(audio) >= 3 * SAMPLE_RATE:
                    self.heard.add(language)
        options = DecodingOptions(language=language, without_timestamps=True)
        text = str(decode(model, features, options).text)
        return collapse_loops(text).strip()


def transcribe_forever(jobs: "queue.Queue[Job]", out: Transcripts) -> None:
    # MLX arrays belong to the thread that made them, so loading and
    # Transcription share this one thread.
    import mlx_whisper

    print("Loading the Speech model...")
    model = speech_model_path()
    silence = np.zeros(SAMPLE_RATE, np.float32)
    mlx_whisper.transcribe(silence, path_or_hf_repo=model)
    print("Ready.")
    quick = QuickWhisper(model)
    while True:
        audio, language, live = jobs.get()
        if live:
            live.update(audio, partial(quick, language=language))
            out.live.emit(live)
            continue
        start = time.perf_counter()
        result = mlx_whisper.transcribe(
            audio, path_or_hf_repo=model, language=language or None
        )
        seconds = time.perf_counter() - start
        text = collapse_loops(str(result["text"])).strip()
        out.ready.emit(text, seconds)


def draw_icon(state: str) -> QIcon:
    """Menu bar icon: a ring when idle, a dot while recording, dots while
    transcribing. A placeholder until the mascot exists."""
    pixmap = QPixmap(36, 36)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(Qt.GlobalColor.black)
    painter.setPen(Qt.PenStyle.NoPen)
    center = QPointF(9, 9)
    if state == "recording":
        painter.drawEllipse(center, 7, 7)
    elif state == "transcribing":
        for i in range(8):
            angle = i * math.pi / 4
            dot = center + QPointF(math.cos(angle), math.sin(angle)) * 6
            painter.drawEllipse(dot, 1.5, 1.5)
    else:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(Qt.GlobalColor.black)
        painter.drawEllipse(center, 6.5, 6.5)
    painter.end()
    icon = QIcon(pixmap)
    icon.setIsMask(True)  # macOS tints it for light and dark menu bars
    return icon


def add_choice(
    menu: QMenu,
    title: str,
    options: dict[str, bool] | dict[str, str],
    current: object,
    pick: Callable[[object], None],
) -> None:
    fill_choice(menu.addMenu(title), options, current, pick)


def fill_choice(
    submenu: QMenu,
    options: dict[str, bool] | dict[str, str],
    current: object,
    pick: Callable[[object], None],
) -> None:
    submenu.clear()
    group = QActionGroup(submenu)
    for label, value in options.items():
        action = QAction(label, group, checkable=True)
        action.setChecked(value == current)
        action.triggered.connect(lambda _=False, v=value: pick(v))
        submenu.addAction(action)


def main() -> None:
    argparse.ArgumentParser(prog="skaz", description=__doc__).parse_args()
    # Write each status line at once, also when output goes to a log file.
    sys.stdout.reconfigure(line_buffering=True)  # type: ignore[union-attr]
    if sys.platform != "darwin":
        raise SystemExit("For now Skaz runs on macOS only.")

    from skaz import macos

    # Network is used only to download the Speech model (ADR 0002).
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    macos.prepare_app()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    # Ctrl+C quits cleanly. Python handles signals only between Qt events,
    # so a timer wakes it up.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(200)

    settings = QSettings("Skaz", "Skaz")
    hold = bool(settings.value("hold", False, type=bool))
    language = str(settings.value("language", ""))
    microphone = str(settings.value("microphone", ""))
    live_text = bool(settings.value("live_text", True, type=bool))
    keep_history = bool(settings.value("keep_history", True, type=bool))
    data = QStandardPaths.StandardLocation.GenericDataLocation
    history = History(
        Path(QStandardPaths.writableLocation(data)) / "Skaz" / "history.json"
    )
    default_hotkey = (macos.SPACE, macos.OPTION | macos.SHIFT, "⌥⇧Space")
    hotkey = (
        int(str(settings.value("hotkey_key", default_hotkey[0]))),
        int(str(settings.value("hotkey_modifiers", default_hotkey[1]))),
        str(settings.value("hotkey_label", default_hotkey[2])),
    )
    # An older Skaz could save a Hotkey that takes over Cmd+C and the like.
    problem = macos.hotkey_problem(hotkey[0], hotkey[1])
    if problem:
        print(f"{hotkey[2]}: {problem} Back to {default_hotkey[2]}.")
        hotkey = default_hotkey
        for name, value in zip(
            ("key", "modifiers", "label"), hotkey, strict=True
        ):
            settings.setValue(f"hotkey_{name}", value)

    icons = {s: draw_icon(s) for s in ("idle", "recording", "transcribing")}
    tray = QSystemTrayIcon(icons["idle"])
    tray.setToolTip("Skaz")
    pending = 0

    def show_state() -> None:
        state = "transcribing" if pending else "idle"
        tray.setIcon(icons["recording" if dictation.recording else state])

    transcripts = Transcripts()
    jobs: queue.Queue[Job] = queue.Queue()
    threading.Thread(
        target=transcribe_forever, args=(jobs, transcripts), daemon=True
    ).start()

    def copy_to_clipboard(text: str, seconds: float) -> None:
        nonlocal pending
        pending -= 1
        show_state()
        if not text:
            print("Nothing recognized.")
            if not dictation.recording:
                widget.flash("Nothing recognized")
            return
        QApplication.clipboard().setText(text)
        if keep_history:
            history.add(text)
        # Never print the Transcript itself (AGENTS.md).
        print(f"Copied {len(text)} characters in {seconds:.1f} s.")
        if not dictation.recording:
            widget.flash("✓ Copied", "Paste with Cmd+V")

    transcripts.ready.connect(
        copy_to_clipboard, Qt.ConnectionType.QueuedConnection
    )

    recorder = Recorder()
    widget = Widget(
        lambda: recorder.level, lambda: dictation.click(), settings
    )
    macos.make_overlay(int(widget.winId()))
    unregister_escape = None
    live = LiveText()
    live_busy = False

    def update_live() -> None:
        nonlocal live_busy
        # One try at a time: a slower Mac just updates less often.
        if not live_busy and dictation.recording:
            live_busy = True
            jobs.put((recorder.so_far(), language, live))

    def show_live(updated: LiveText) -> None:
        nonlocal live_busy
        live_busy = False
        # The try may belong to a Dictation that has ended.
        if dictation.recording and updated is live:
            widget.live(live.steady, live.draft)

    live_timer = QTimer()
    live_timer.timeout.connect(update_live)
    transcripts.live.connect(show_live, Qt.ConnectionType.QueuedConnection)

    def start() -> None:
        nonlocal unregister_escape, live
        recorder.start(microphone)
        live = LiveText()
        if live_text:
            live_timer.start(100)
        # Esc is ours only while recording, so other apps keep it.
        unregister_escape = macos.register(
            macos.ESCAPE, 0, dictation.escape, lambda: None
        )
        show_state()
        widget.recording(recorder.microphone)
        if microphone and recorder.microphone != microphone:
            print(f"{microphone} is not connected.")
        print(f"Listening on {recorder.microphone}...")

    def finish() -> Audio:
        if unregister_escape:
            unregister_escape()
        live_timer.stop()
        audio = recorder.stop()
        show_state()
        return audio

    def stop() -> None:
        nonlocal pending
        audio = finish()
        if len(audio) < MIN_SECONDS * SAMPLE_RATE:
            print("Too short, nothing to transcribe.")
            widget.flash("Too short")
            return
        if is_silent(audio):
            print(f"Heard only silence from {recorder.microphone}.")
            print("Is it muted? Nothing copied.")
            widget.flash(
                "Heard only silence", f"Is {recorder.microphone} muted?"
            )
            return
        print(f"Transcribing {len(audio) / SAMPLE_RATE:.1f} s...")
        pending += 1
        show_state()
        widget.busy("Transcribing…")
        jobs.put((audio, language, None))

    def cancel() -> None:
        finish()
        print("Cancelled, nothing copied.")
        widget.flash("Cancelled")

    dictation = Dictation(hold, start, stop, cancel)
    unregister_hotkey: Callable[[], None] | None = None

    def register_hotkey(key: int, modifiers: int) -> str:
        nonlocal unregister_hotkey
        try:
            unregister_hotkey = macos.register(
                key, modifiers, dictation.press, dictation.release
            )
        except OSError as error:
            return str(error)
        return ""

    def pause_hotkey() -> None:
        nonlocal unregister_hotkey
        if unregister_hotkey:
            unregister_hotkey()
            unregister_hotkey = None

    def resume_hotkey() -> None:
        if unregister_hotkey is None:
            register_hotkey(hotkey[0], hotkey[1])

    def apply_hotkey(key: int, qt_modifiers: int, label: str) -> str:
        nonlocal hotkey
        pause_hotkey()
        modifiers = macos.modifiers_from_qt(qt_modifiers)
        error = macos.hotkey_problem(key, modifiers)
        error = error or register_hotkey(key, modifiers)
        if error:
            register_hotkey(hotkey[0], hotkey[1])
            return error
        hotkey = (key, modifiers, label)
        settings.setValue("hotkey_key", key)
        settings.setValue("hotkey_modifiers", modifiers)
        settings.setValue("hotkey_label", label)
        hint.setText(f"{label} to dictate")
        return ""

    error = register_hotkey(hotkey[0], hotkey[1])
    if error:
        raise SystemExit(f"{hotkey[2]}: {error} Quit the other Skaz?")
    settings_window = SettingsWindow(
        hotkey[2], pause_hotkey, apply_hotkey, resume_hotkey
    )

    def open_settings() -> None:
        settings_window.show()
        settings_window.raise_()
        macos.activate()
        settings_window.activateWindow()

    def pick_mode(value: object) -> None:
        dictation.hold = bool(value)
        settings.setValue("hold", dictation.hold)

    def pick_language(value: object) -> None:
        nonlocal language
        language = str(value)
        settings.setValue("language", language)

    def pick_live_text(value: object) -> None:
        nonlocal live_text
        live_text = bool(value)
        settings.setValue("live_text", live_text)

    def pick_microphone(value: object) -> None:
        nonlocal microphone
        microphone = str(value)
        settings.setValue("microphone", microphone)

    def copy_again(text: str) -> None:
        QApplication.clipboard().setText(text)
        print(f"Copied {len(text)} characters from History.")

    def pick_keep_history(keep: bool) -> None:
        nonlocal keep_history
        keep_history = keep
        settings.setValue("keep_history", keep)
        if not keep:
            history.clear()

    menu = QMenu()
    hint = menu.addAction(f"{hotkey[2]} to dictate")
    hint.setEnabled(False)
    menu.addSeparator()
    history_menu = menu.addMenu("History")

    def show_history() -> None:
        history_menu.clear()
        for text in history.items:
            line = " ".join(text.split())
            label = line if len(line) <= 40 else line[:39] + "…"
            history_menu.addAction(label, partial(copy_again, text))
        if not history.items:
            history_menu.addAction("No Transcripts yet").setEnabled(False)
        history_menu.addSeparator()
        keep = history_menu.addAction("Keep History")
        keep.setCheckable(True)
        keep.setChecked(keep_history)
        keep.toggled.connect(pick_keep_history)
        clear = history_menu.addAction("Clear History", history.clear)
        clear.setEnabled(bool(history.items))

    show_history()
    menu.aboutToShow.connect(show_history)
    menu.addSeparator()
    microphone_menu = menu.addMenu("")

    def show_microphones() -> None:
        # Re-reading devices during a Recording would stop it.
        if dictation.recording:
            return
        default, inputs = microphones()
        options = {f"System default ({default or 'none'})": ""}
        options |= {name: name for name in inputs}
        if microphone and microphone not in inputs:
            options[f"{microphone} (not connected)"] = microphone
        fill_choice(microphone_menu, options, microphone, pick_microphone)
        used = microphone if microphone in inputs else default
        microphone_menu.setTitle(f"Microphone: {used or 'none'}")

    show_microphones()
    menu.aboutToShow.connect(show_microphones)
    add_choice(menu, "Mode", MODES, hold, pick_mode)
    add_choice(menu, "Language", LANGUAGES, language, pick_language)
    add_choice(menu, "Live text", ON_OFF, live_text, pick_live_text)
    menu.addSeparator()
    menu.addAction("Settings…", open_settings)
    menu.addAction("Quit Skaz", app.quit)
    tray.setContextMenu(menu)
    tray.show()

    print(f"Skaz is in the menu bar. {hotkey[2]} to dictate.")
    app.exec()
    print("Bye.")
