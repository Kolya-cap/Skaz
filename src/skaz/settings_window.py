"""The Settings window. For now it holds only the Hotkey."""

from collections.abc import Callable
from typing import override

from PySide6.QtCore import QKeyCombination, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

Mod = Qt.KeyboardModifier
MODIFIERS = Mod.ShiftModifier | Mod.ControlModifier | Mod.AltModifier
MODIFIERS |= Mod.MetaModifier
# Shift alone is not enough: Shift+A would stop the user typing "A".
NEEDED = Mod.ControlModifier | Mod.AltModifier | Mod.MetaModifier
MODIFIER_KEYS = {
    Qt.Key.Key_Shift,
    Qt.Key.Key_Control,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Meta,
    Qt.Key.Key_CapsLock,
}
HINT = "Click the field, then press the new hotkey."

# apply(native key, Qt modifier flags, label) returns an error or "".
Apply = Callable[[int, int, str], str]


class HotkeyField(QLineEdit):
    """Shows the Hotkey. Click it and press keys to record a new one."""

    def __init__(
        self,
        label: str,
        pause: Callable[[], None],
        apply: Apply,
        resume: Callable[[], None],
        status: QLabel,
    ) -> None:
        super().__init__(label)
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Take focus only on click, so opening the window changes nothing.
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._label = label
        self._pause, self._apply, self._resume = pause, apply, resume
        self._status = status
        self._picking = False

    @override
    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        # Carbon would swallow the current Hotkey, so free it while picking.
        self._pause()
        self._picking = True
        self.setText("Press the new hotkey…")
        self._status.setText("Esc keeps the current one.")

    @override
    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        if self._picking:
            self._picking = False
            self._resume()
            self.setText(self._label)
            self._status.setText(HINT)

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self._picking:
            return
        key = Qt.Key(event.key())
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            return
        if key in MODIFIER_KEYS:
            return
        modifiers = event.modifiers() & MODIFIERS
        if not modifiers & NEEDED:
            self._status.setText("Add ⌃, ⌥ or ⌘ to the key.")
            return
        combination = QKeyCombination(modifiers, key)
        label = QKeySequence(combination).toString(
            QKeySequence.SequenceFormat.NativeText
        )
        self._picking = False
        error = self._apply(event.nativeVirtualKey(), modifiers.value, label)
        if error:
            self._status.setText(f"{label}: {error} Kept {self._label}.")
        else:
            self._label = label
            self._status.setText(f"Saved. Press {label} to dictate.")
        self.setText(self._label)
        self.clearFocus()


class SettingsWindow(QWidget):
    def __init__(
        self,
        label: str,
        pause: Callable[[], None],
        apply: Apply,
        resume: Callable[[], None],
    ) -> None:
        super().__init__()
        self.setWindowTitle("Skaz Settings")
        status = QLabel(HINT)
        form = QFormLayout()
        form.addRow(
            "Hotkey:", HotkeyField(label, pause, apply, resume, status)
        )
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(status)
        self.setFixedWidth(380)
