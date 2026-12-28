"""The Settings window: Hotkey, Speech models, History and login."""

from collections.abc import Callable
from typing import override

from PySide6.QtCore import QKeyCombination, Qt, QTimer
from PySide6.QtGui import QFocusEvent, QKeyEvent, QKeySequence, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

Mod = Qt.KeyboardModifier
MODIFIERS = Mod.ShiftModifier | Mod.ControlModifier | Mod.AltModifier
MODIFIERS |= Mod.MetaModifier
MODIFIER_KEYS = {
    Qt.Key.Key_Shift,
    Qt.Key.Key_Control,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Meta,
    Qt.Key.Key_CapsLock,
}
GREEN, RED, BLUE = "#34c759", "#ff453a", "#0a84ff"
HINT = "Click the button and press the new keys. It works at once."
LOST_FOCUS = (
    "Cancelled: the window lost focus. If something else opened, macOS "
    "already uses those keys."
)
BUTTON = (
    "QPushButton {{ padding: 6px 12px; border-radius: 6px;"
    " background: palette(button); {} }}"
)
SAVED_MS = 2000

# apply(native key, Qt modifier flags, label) returns a problem or "".
Apply = Callable[[int, int, str], str]


class HotkeyButton(QPushButton):
    """Shows the Hotkey. Click it, then press keys to set a new one."""

    def __init__(
        self,
        label: str,
        pause: Callable[[], None],
        apply: Apply,
        resume: Callable[[], None],
        status: QLabel,
    ) -> None:
        super().__init__(label)
        self.setMinimumWidth(220)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setToolTip("Click, then press the new keys")
        self._label = label
        self._pause, self._apply, self._resume = pause, apply, resume
        self._status = status
        self._picking = False
        self._calm = QTimer(self)
        self._calm.setSingleShot(True)
        self._calm.timeout.connect(lambda: self._look(""))
        self.clicked.connect(self._start)
        self._look("")
        self._say(HINT)

    def _look(self, border: str) -> None:
        line = f"2px solid {border}" if border else "1px solid #8e8e93"
        self.setStyleSheet(BUTTON.format(f"border: {line};"))

    def _say(self, text: str, color: str = "") -> None:
        self._status.setText(text)
        self._status.setStyleSheet(f"color: {color};" if color else "")

    def _start(self) -> None:
        if self._picking:
            return
        # Carbon would swallow the current Hotkey, so free it while picking.
        self._pause()
        self._picking = True
        self.setText("Press the new keys…")
        self._look(BLUE)
        self._say("Press the new keys now. Esc keeps the current one.")
        self.setFocus()

    def _stop(self) -> None:
        self._picking = False
        self.setText(self._label)
        self.clearFocus()

    @override
    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if self._picking:
            # macOS handles its own shortcuts, such as Cmd+Space for
            # Spotlight, before Skaz sees them, and the window loses focus.
            self._cancel(LOST_FOCUS, RED)

    def _cancel(self, text: str, color: str = "") -> None:
        self._stop()
        self._resume()
        self._look(color)
        self._say(text, color)
        if color:
            self._calm.start(SAVED_MS)

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._picking:
            super().keyPressEvent(event)
            return
        key = Qt.Key(event.key())
        if key == Qt.Key.Key_Escape:
            self._cancel(HINT)
            return
        if key in MODIFIER_KEYS:
            return
        modifiers = event.modifiers() & MODIFIERS
        label = QKeySequence(QKeyCombination(modifiers, key)).toString(
            QKeySequence.SequenceFormat.NativeText
        )
        problem = self._apply(event.nativeVirtualKey(), modifiers.value, label)
        if problem:
            self._stop()
            self._look(RED)
            self._say(f"{label}: {problem} Kept {self._label}.", RED)
        else:
            self._label = label
            self._stop()
            self._look(GREEN)
            self._say(f"✓ Saved. Press {label} to dictate.", GREEN)
        self._calm.start(SAVED_MS)


class HotkeyBox(QWidget):
    def __init__(
        self,
        label: str,
        pause: Callable[[], None],
        apply: Apply,
        resume: Callable[[], None],
    ) -> None:
        super().__init__()
        status = QLabel()
        status.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(HotkeyButton(label, pause, apply, resume, status))
        layout.addWidget(status)


class LoginBox(QWidget):
    """Starts Skaz at login. macOS keeps the choice, not Skaz."""

    def __init__(
        self, is_on: Callable[[], bool], turn: Callable[[bool], str]
    ) -> None:
        super().__init__()
        self._is_on, self._turn = is_on, turn
        self._switch = QCheckBox("Start Skaz when you log in")
        self._switch.clicked.connect(self._on_click)
        self._problem = QLabel()
        self._problem.setWordWrap(True)
        self._problem.setStyleSheet(f"color: {RED};")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._switch)
        layout.addWidget(self._problem)
        self._problem.hide()

    @override
    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        # It can also be changed in System Settings.
        self._switch.setChecked(self._is_on())

    def _on_click(self, on: bool) -> None:
        problem = self._turn(on)
        self._switch.setChecked(self._is_on())
        self._problem.setText(problem)
        self._problem.setVisible(bool(problem))


class SettingsWindow(QWidget):
    def __init__(
        self,
        hotkey: QWidget,
        models: QWidget,
        keep_history: bool,
        pick_keep_history: Callable[[bool], None],
        login: QWidget | None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Skaz Settings")
        keep = QCheckBox("Keep the last 10 texts so you can copy them again")
        keep.setChecked(keep_history)
        keep.toggled.connect(pick_keep_history)
        hint = QLabel("Turning this off deletes the texts kept so far.")
        hint.setStyleSheet("color: #8e8e93; font-size: 11px;")
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        sections: list[tuple[str, list[QWidget]]] = [
            ("Hotkey", [hotkey]),
            ("Speech models", [models]),
            ("History", [keep, hint]),
        ]
        if login:
            sections.append(("Login", [login]))
        for title, parts in sections:
            layout.addWidget(QLabel(f"<h3>{title}</h3>"))
            for part in parts:
                layout.addWidget(part)
        self.setFixedWidth(520)
