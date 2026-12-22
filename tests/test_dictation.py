from skaz.dictation import Dictation


def make(hold: bool) -> tuple[Dictation, list[str]]:
    calls: list[str] = []
    dictation = Dictation(
        hold,
        lambda: calls.append("start"),
        lambda: calls.append("stop"),
        lambda: calls.append("cancel"),
    )
    return dictation, calls


def test_toggle_mode_starts_and_stops_on_presses() -> None:
    dictation, calls = make(hold=False)
    dictation.press()
    dictation.release()
    dictation.press()
    dictation.release()
    assert calls == ["start", "stop"]


def test_hold_mode_stops_on_release_and_ignores_repeats() -> None:
    dictation, calls = make(hold=True)
    dictation.press()
    dictation.press()
    dictation.release()
    assert calls == ["start", "stop"]


def test_escape_cancels_only_while_recording() -> None:
    dictation, calls = make(hold=False)
    dictation.escape()
    dictation.press()
    dictation.escape()
    dictation.press()
    assert calls == ["start", "cancel", "start"]
