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
