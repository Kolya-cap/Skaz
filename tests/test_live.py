import numpy as np

from skaz.dictation import Audio
from skaz.live import LONGEST, RATE, LiveText, StreamText, phrase_end


def speech(seconds: float, level: float = 0.1) -> Audio:
    t = np.arange(int(RATE * seconds)) / RATE
    return (level * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(seconds: float) -> Audio:
    return np.zeros(int(RATE * seconds), np.float32)


def test_phrase_ends_at_a_pause_but_not_at_a_short_gap() -> None:
    assert phrase_end(np.concatenate([speech(1), silence(0.3)])) == 0
    gap = np.concatenate([speech(1), silence(0.3), speech(1)])
    assert phrase_end(gap) == 0
    two = np.concatenate([silence(1), speech(1), silence(1), speech(1)])
    assert 2 * RATE < phrase_end(two) < 3 * RATE


def test_endless_speech_is_cut_at_its_quietest_moment() -> None:
    before = LONGEST / RATE - 2
    audio = np.concatenate([speech(before), speech(0.2, 0.01), speech(2)])
    assert abs(phrase_end(audio) / RATE - before) <= 0.2


def test_words_two_tries_agree_on_become_steady() -> None:
    tries = iter(["deploy it two", "deploy it to prod"])
    live = LiveText(lambda _: next(tries))
    live.update(speech(1.5))
    assert (live.steady, live.draft) == ("", "deploy it two")
    live.update(speech(2))
    assert (live.steady, live.draft) == ("deploy it", "to prod")


def test_a_fixed_phrase_is_kept_and_not_transcribed_again() -> None:
    heard: list[int] = []

    def transcribe(audio: Audio) -> str:
        heard.append(len(audio))
        return "First phrase." if len(heard) == 1 else "Second"

    live = LiveText(transcribe)
    first = np.concatenate([speech(2), silence(1)])
    live.update(first)
    assert (live.steady, live.draft) == ("First phrase.", "")
    live.update(np.concatenate([first, speech(1.5)]))
    assert (live.steady, live.draft) == ("First phrase.", "Second")
    assert heard[1] < 2 * RATE


def test_silence_is_never_transcribed() -> None:
    live = LiveText(lambda _: "Thank you.")
    live.update(silence(5))
    assert live.steady == live.draft == ""


def test_silence_before_a_phrase_does_not_count_as_speech() -> None:
    live = LiveText(lambda _: "Thanks.")
    live.update(np.concatenate([silence(2), speech(1)]))
    assert live.steady == live.draft == ""


def test_a_stream_gets_only_the_new_audio() -> None:
    heard: list[int] = []

    def feed(audio: Audio) -> str:
        heard.append(len(audio))
        return " word"

    live = StreamText(feed)
    live.update(speech(1))
    live.update(speech(1.5))
    assert heard == [RATE, RATE // 2]
    assert live.steady == " word word"
