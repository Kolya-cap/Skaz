"""Live text: what the user has said so far, shown while they speak.

LiveText is for models that cannot stream: the current phrase is
transcribed again and again from its start. At a pause the phrase is fixed
and a new one begins. StreamText is for models that can.
"""

from collections.abc import Callable

import numpy as np

from skaz.dictation import FRAME, SILENCE, Audio, is_silent, loudness

RATE = 16_000
PAUSE = 6  # frames of 100 ms that end a phrase
FIRST = RATE * 3 // 2  # on less, Whisper often invents a "Thank you"
LONGEST = 20 * RATE  # Whisper hears 30 s at most


def phrase_end(audio: Audio) -> int:
    """Where the first phrase ends, in samples, or 0 if it still goes on."""
    levels = loudness(audio)
    loud = np.flatnonzero(levels >= SILENCE)
    if not len(loud):
        return 0
    # A pause is a gap between loud frames, or after the last one.
    gaps = np.diff(np.append(loud, len(levels))) > PAUSE
    if gaps.any():
        return int(loud[gaps.argmax()] + 1 + PAUSE) * FRAME
    if len(audio) >= LONGEST:
        # No pause for too long: cut at the quietest moment of the last 5 s.
        return int(len(levels) - 50 + levels[-50:].argmin()) * FRAME
    return 0


class LiveText:
    """The text of one Dictation while it is still being recorded."""

    def __init__(self, transcribe: Callable[[Audio], str]) -> None:
        self._transcribe = transcribe
        self.steady = ""  # fixed phrases and words two tries agree on
        self.draft = ""  # the newest words, which may still change
        self._fixed: list[str] = []
        self._start = 0
        self._last: list[str] = []

    def update(self, audio: Audio) -> None:
        """Take in the whole Recording so far."""
        rest = audio[self._start :]
        if is_silent(rest):
            # Keep the last 0.5 s: a word may be starting there.
            self._start += max(0, len(rest) - RATE // 2)
            return
        # Drop the silence before the phrase: Whisper invents words on it.
        first = int((loudness(rest) >= SILENCE).argmax())
        lead = max(0, first - 3) * FRAME
        self._start += lead
        rest = rest[lead:]
        end = phrase_end(rest)
        if end:
            self._fixed.append(self._transcribe(rest[:end]))
            self._start += end
            self._last = []
            self._show([], 0)
        elif len(rest) >= FIRST:
            words = self._transcribe(rest).split()
            agreed = 0
            for old, new in zip(self._last, words, strict=False):
                if old != new:
                    break
                agreed += 1
            self._last = words
            self._show(words, agreed)

    def _show(self, words: list[str], agreed: int) -> None:
        self.steady = " ".join([*self._fixed, *words[:agreed]])
        self.draft = " ".join(words[agreed:])


class StreamText:
    """Live text from a streaming model. Shown words never change."""

    def __init__(self, feed: Callable[[Audio], str | None]) -> None:
        self.steady = self.draft = ""
        self._feed = feed
        self._done = 0

    def update(self, audio: Audio) -> None:
        """Take in the whole Recording so far."""
        new, self._done = audio[self._done :], len(audio)
        self.steady += self._feed(new) or ""
