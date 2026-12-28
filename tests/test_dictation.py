import numpy as np
import numpy.typing as npt

from skaz.dictation import (
    Dictation,
    collapse_loops,
    far_stretches,
    has_voice,
    is_silent,
    without,
    without_inventions,
)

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


def noise(level: float, seconds: float = 3.0) -> npt.NDArray[np.float32]:
    samples = np.random.default_rng(0).standard_normal(int(RATE * seconds))
    return (samples * level).astype(np.float32)


def clicks() -> npt.NDArray[np.float32]:
    fade = np.exp(-np.arange(RATE // 2) / 90).astype(np.float32)
    return noise(0.002) + noise(0.3) * np.tile(fade, 6)


def test_a_quiet_voice_is_told_from_louder_noise() -> None:
    word = np.concatenate([noise(0.002, 1), tone(0.011, 0.2)])
    assert has_voice(tone(0.1))
    assert has_voice(word + noise(0.002, 1.2))
    for sound in (noise(0.02), clicks(), noise(0.02, 0.01)):
        assert not has_voice(sound)


def test_text_whisper_invents_without_a_voice_is_dropped() -> None:
    credits = "Продолжение следует... Продолжение следует..."
    for sound in (noise(0.02), clicks()):
        assert not is_silent(sound)
        assert without_inventions(credits, sound) == ""
        assert without_inventions("Thank you.", sound) == ""
    assert without_inventions("Спасибо.", tone(0.1)) == "Спасибо."
    whispered = "can you hear me"
    assert without_inventions(whispered, noise(0.02)) == whispered


def test_people_nearby_are_found_and_cut_out() -> None:
    user, others = tone(0.1, 3), tone(0.03, 6)
    audio = np.concatenate([user, others, user, others])
    stretches, limit = far_stretches(audio)
    assert len(stretches) == 2
    for start, end in stretches:
        assert np.abs(audio[start:end]).max() < 0.04  # none of the user
    assert 0.03 < limit < 0.1
    rest = without(audio, stretches)
    assert len(rest) < len(audio) - 8 * RATE
    assert np.count_nonzero(np.abs(rest) > 0.09) == np.count_nonzero(
        np.abs(audio) > 0.09
    )


def test_short_pauses_and_quieter_words_stay() -> None:
    pause = np.concatenate([tone(0.1, 2), tone(0.02, 2), tone(0.1, 2)])
    softer = np.concatenate([tone(0.1, 3), tone(0.07, 5)])
    for audio in (pause, softer, tone(0.1, 0.5)):
        assert far_stretches(audio)[0] == []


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
