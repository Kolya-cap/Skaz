import numpy as np
import numpy.typing as npt

from skaz.dictation import Dictation, collapse_loops, is_silent

RATE = 16_000


def tone(amplitude: float, seconds: float = 1.0) -> npt.NDArray[np.float32]:
    t = np.arange(int(RATE * seconds)) / RATE
    return (amplitude * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def test_silence_and_room_noise_are_silent() -> None:
    noise = np.random.default_rng(0).standard_normal(RATE) * 0.003
    assert is_silent(np.zeros(RATE, np.float32))
    assert is_silent(noise.astype(np.float32))
    assert is_silent(np.zeros(10, np.float32))


def test_quiet_speech_level_is_not_silent() -> None:
    quiet = tone(0.011)  # RMS about 0.008, like quiet built-in mic speech
    burst = np.concatenate([np.zeros(RATE, np.float32), tone(0.05, 0.2)])
    assert not is_silent(quiet)
    assert not is_silent(burst)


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


def test_click_stops_in_hold_mode_and_release_does_nothing_after() -> None:
    dictation, calls = make(hold=True)
    dictation.click()
    dictation.press()
    dictation.click()
    dictation.release()
    assert calls == ["start", "stop"]


def test_a_stuck_whisper_loop_is_shortened() -> None:
    stuck = "Вроде бы хорошо. Пу" + "-пура" * 70 + "-п"
    assert collapse_loops(stuck) == "Вроде бы хорошо. Пу-пура-пура-пура"
    assert collapse_loops("Thank you. " * 20) == "Thank you. " * 3


def test_real_repeats_and_numbers_are_kept() -> None:
    for text in ("Ха-ха-ха-ха!", "нет, нет, нет", "10" * 12, "1" + " 000" * 9):
        assert collapse_loops(text) == text
