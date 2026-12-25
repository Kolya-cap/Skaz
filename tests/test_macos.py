import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")


def test_qt_command_and_control_map_to_carbon() -> None:
    from PySide6.QtCore import Qt

    from skaz import macos

    mod = Qt.KeyboardModifier
    # On macOS Qt calls Command "Control" and Control "Meta".
    assert macos.modifiers_from_qt(mod.ControlModifier.value) == macos.COMMAND
    assert macos.modifiers_from_qt(mod.MetaModifier.value) == macos.CONTROL
    both = (mod.AltModifier | mod.ShiftModifier).value
    assert macos.modifiers_from_qt(both) == macos.OPTION | macos.SHIFT


def test_app_and_system_shortcuts_cannot_be_the_hotkey() -> None:
    from skaz import macos

    c, v, a = 8, 9, 0
    assert macos.hotkey_problem(c, macos.COMMAND)
    assert macos.hotkey_problem(v, macos.COMMAND | macos.SHIFT)
    assert macos.hotkey_problem(a, macos.SHIFT)
    near = macos.CONTROL | macos.OPTION
    taken = next(k for k in macos.system_hotkeys() if k[1] & near)
    assert macos.hotkey_problem(*taken)
    assert not macos.hotkey_problem(macos.SPACE, macos.OPTION | macos.SHIFT)


def test_a_free_lone_key_may_be_the_hotkey_alone() -> None:
    from skaz import macos

    # macOS may use some of them itself, such as Help or F14 for brightness.
    taken = {key for key, modifiers in macos.system_hotkeys() if not modifiers}
    free = next(iter(macos.LONE_KEYS - taken))
    letter_a = 0
    assert not macos.hotkey_problem(free, 0)
    assert macos.hotkey_problem(letter_a, 0)
