"""Skaz: press the Hotkey, speak, get the Transcript on the clipboard.

Lives in the menu bar and shows the Widget during a Dictation.
"""

import argparse
import math
import platform
import signal
import sys
from collections.abc import Callable
from datetime import date
from functools import partial
from importlib.metadata import version
from pathlib import Path

from PySide6.QtCore import (
    QLockFile,
    QMicrophonePermission,
    QPointF,
    QSettings,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
)
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QIcon,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)

from skaz import diagnostics
from skaz.dictation import Audio, Dictation, is_silent
from skaz.history import History
from skaz.model_manager import LiveSession, ModelManager, Result, Speech
from skaz.models import CATALOG
from skaz.models_box import ModelsBox
from skaz.recorder import SAMPLE_RATE, Recorder, microphones
from skaz.settings_window import HotkeyBox, LoginBox, SettingsWindow
from skaz.stats import Entry, Stats, summarize
from skaz.stats_window import StatsWindow
from skaz.widget import Widget

MIN_SECONDS = 0.3
MODES = {"Press to start, press to stop": False, "Hold while speaking": True}
ON_OFF = {"On": True, "Off": False}
LANGUAGES = {"Detect automatically": "", "Russian": "ru", "English": "en"}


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
) -> QMenu:
    submenu = menu.addMenu(title)
    fill_choice(submenu, options, current, pick)
    return submenu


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

    macos.prepare_app()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    # Ctrl+C quits cleanly. Python handles signals only between Qt events,
    # so a timer wakes it up.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    wake = QTimer()
    wake.timeout.connect(lambda: None)
    wake.start(200)

    data = QStandardPaths.StandardLocation.GenericDataLocation
    folder = Path(QStandardPaths.writableLocation(data)) / "Skaz"
    folder.mkdir(parents=True, exist_ok=True)
    # Two copies would both answer the Hotkey.
    lock = QLockFile(str(folder / "skaz.lock"))
    lock.setStaleLockTime(0)  # held for as long as Skaz runs
    if not lock.tryLock(0) and lock.error() == lock.LockError.LockFailedError:
        macos.activate()
        QMessageBox.information(
            None,
            "Skaz",
            "Skaz is already running. Look for its ring in the menu bar.",
        )
        return
    diagnostics.start(folder)

    settings = QSettings("Skaz", "Skaz")
    hold = bool(settings.value("hold", False, type=bool))
    language = str(settings.value("language", ""))
    microphone = str(settings.value("microphone", ""))
    live_text = bool(settings.value("live_text", True, type=bool))
    keep_history = bool(settings.value("keep_history", True, type=bool))
    history = History(folder / "history.json")
    stats = Stats(folder / "stats.jsonl")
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

    manager = ModelManager()

    def copy_to_clipboard(result: Result) -> None:
        nonlocal pending
        pending -= 1
        show_state()
        text = result.text
        outcome = "copied" if text else "nothing"
        stats.add(
            Entry(
                day=date.today().isoformat(),
                model=result.model,
                speech=round(result.speech, 1),
                wait=round(result.wait, 2),
                outcome="failed" if result.failed else outcome,
            )
        )
        if result.failed:
            if not dictation.recording:
                widget.flash("Transcription failed", "Please try again")
            return
        if not text:
            print("Nothing recognized.")
            if not dictation.recording:
                widget.flash("Nothing recognized")
            return
        QApplication.clipboard().setText(text)
        if keep_history:
            history.add(text)
        # Never print the Transcript itself (AGENTS.md).
        print(f"Copied {len(text)} characters in {result.wait:.1f} s.")
        if not dictation.recording:
            widget.flash("✓ Copied", "Paste with Cmd+V")

    manager.ready.connect(
        copy_to_clipboard, Qt.ConnectionType.QueuedConnection
    )

    recorder = Recorder()
    widget = Widget(
        lambda: recorder.level, lambda: dictation.click(), settings
    )
    macos.make_overlay(int(widget.winId()))
    unregister_escape = None
    live = LiveSession()
    live_busy = False

    def update_live() -> None:
        nonlocal live_busy
        # One try at a time: a slower Mac just updates less often.
        if not live_busy and dictation.recording:
            live_busy = True
            manager.put(Speech(recorder.so_far(), language, live))

    def show_live(updated: LiveSession) -> None:
        nonlocal live_busy
        live_busy = False
        # The try may belong to a Dictation that has ended.
        if dictation.recording and updated is live and live.text:
            widget.live(live.text.steady, live.text.draft)

    live_timer = QTimer()
    live_timer.timeout.connect(update_live)
    manager.live.connect(show_live, Qt.ConnectionType.QueuedConnection)

    no_access = QMessageBox()
    no_access.setText("Skaz has no access to the microphone")
    no_access.setInformativeText(
        "Turn Skaz on in System Settings > Privacy & Security > Microphone. "
        "Then quit Skaz and open it again."
    )
    no_access.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
    no_access.addButton(
        "Open System Settings", QMessageBox.ButtonRole.AcceptRole
    ).clicked.connect(
        lambda: QDesktopServices.openUrl(QUrl(macos.MICROPHONE_SETTINGS))
    )

    def microphone_denied() -> bool:
        """Whether macOS blocks the microphone; if so, tell the user."""
        access = app.checkPermission(QMicrophonePermission())
        if access != Qt.PermissionStatus.Denied:
            return False
        bring_up(no_access)
        return True

    def start() -> None:
        nonlocal unregister_escape, live
        # Without access macOS records silence and reports no error.
        if microphone_denied():
            dictation.recording = False
            return
        if not manager.usable():
            dictation.recording = False
            widget.flash("No Speech model yet", "See Settings in the menu")
            return
        recorder.start(microphone)
        live = LiveSession()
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
        manager.put(Speech(audio, language))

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

    hotkey_error = register_hotkey(hotkey[0], hotkey[1])

    def pick_keep_history(keep: bool) -> None:
        nonlocal keep_history
        keep_history = keep
        settings.setValue("keep_history", keep)
        if not keep:
            history.clear()

    # Only the app can open at login and ask for the microphone. From a
    # terminal macOS would take the terminal for Skaz.
    is_app = bool(getattr(sys, "frozen", False))
    settings_window = SettingsWindow(
        HotkeyBox(hotkey[2], pause_hotkey, apply_hotkey, resume_hotkey),
        ModelsBox(manager),
        keep_history,
        pick_keep_history,
        LoginBox(macos.starts_at_login, macos.start_at_login)
        if is_app
        else None,
    )

    stats_window = StatsWindow(stats)

    def bring_up(window: QWidget) -> None:
        window.show()
        window.raise_()
        macos.activate()
        window.activateWindow()

    def open_settings() -> None:
        bring_up(settings_window)

    def open_stats() -> None:
        stats_window.refresh()
        bring_up(stats_window)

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

    def copy_diagnostics() -> None:
        # No name: many carry the one of their owner ("Anna's AirPods").
        used = "picked in the menu" if microphone else "system default"
        facts = [
            f"Skaz {version('skaz')}, macOS {platform.mac_ver()[0]}",
            macos.computer(),
            "Speech models: "
            + ", ".join(f"{k} {s.kind}" for k, s in manager.states.items()),
            f"Microphone: {used}",
            f"Hotkey: {hotkey[2]}, {'hold' if dictation.hold else 'toggle'}",
            f"Language: {language or 'automatic'}",
            f"Live text: {'on' if live_text else 'off'}",
        ]
        text = diagnostics.report(facts, summarize(stats.entries()), folder)
        QApplication.clipboard().setText(text)
        if not dictation.recording:
            widget.flash("✓ Diagnostics copied", "Paste them into a message")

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
            empty = "No Transcripts yet" if keep_history else "History is off"
            history_menu.addAction(empty).setEnabled(False)
        history_menu.addSeparator()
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
    language_menu = add_choice(
        menu, "Language", LANGUAGES, language, pick_language
    )
    add_choice(menu, "Live text", ON_OFF, live_text, pick_live_text)
    menu.addSeparator()
    menu.addAction("Stats…", open_stats)
    menu.addAction("Settings…", open_settings)
    menu.addAction("Copy diagnostics", copy_diagnostics)
    menu.addAction("Quit Skaz", app.quit)

    def on_model_change(key: str) -> None:
        if key != manager.active or manager.states[key].kind != "active":
            return
        settings.setValue("speech_model", key)
        # The other models always detect the language themselves.
        picks = CATALOG[key].picks_language
        language_menu.setEnabled(picks)
        language_menu.setTitle("Language" if picks else "Language: automatic")

    manager.changed.connect(on_model_change)
    here = [k for k, s in manager.states.items() if s.kind == "ready"]
    chosen = str(settings.value("speech_model", "whisper"))
    if chosen in here:
        manager.use(chosen)
    elif here:
        manager.use(here[0])
    else:
        manager.download(chosen if chosen in CATALOG else "whisper")
        open_settings()
    tray.setContextMenu(menu)
    tray.show()
    if hotkey_error:
        print(f"{hotkey[2]}: {hotkey_error}")
        widget.flash(f"{hotkey[2]} is taken", "Pick another in Settings")
        open_settings()

    if is_app:
        # Now, not in the middle of the first Dictation. macOS asks only once.
        app.requestPermission(
            QMicrophonePermission(), app, lambda _: microphone_denied()
        )

    print(f"Skaz is in the menu bar. {hotkey[2]} to dictate.")
    app.exec()
    manager.close()
    print("Bye.")
