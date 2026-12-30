"""Running the Speech models, all on MLX (ADR 0003).

MLX arrays belong to the thread that made them: load and use an engine in
one thread.
"""

import sys
from collections.abc import Callable
from types import ModuleType
from typing import Any, Protocol

import numpy as np

from skaz.dictation import (
    FRAME,
    SILENCE,
    Audio,
    collapse_loops,
    far_stretches,
    is_silent,
    loudness,
    without,
    without_inventions,
)
from skaz.live import RATE, LiveText, StreamText

LONGEST = 30 * RATE  # the most a Speech model gets at once
# Freed memory MLX may keep for reuse, in bytes. Its own limit is gigabytes.
SPARE_MEMORY = 256 * 1024**2


class Live(Protocol):
    steady: str
    draft: str

    def update(self, audio: Audio) -> None: ...


class Engine(Protocol):
    def transcribe(self, audio: Audio, language: str) -> str: ...

    def live(self, language: str) -> Live: ...

    def close(self) -> None: ...


def pieces(audio: Audio) -> list[Audio]:
    """Cut a long Recording at quiet moments."""
    parts = []
    while len(audio) > LONGEST:
        last = loudness(audio[LONGEST - 5 * RATE : LONGEST])
        cut = LONGEST - 5 * RATE + int(last.argmin()) * FRAME
        parts.append(audio[:cut])
        audio = audio[cut:]
    return [*parts, audio]


def skip_word_timings() -> None:
    """Let mlx_whisper load without numba and scipy, which are not installed.

    It needs these 230 MB only to time single words, and Skaz never asks for
    that.
    """
    timing = ModuleType("mlx_whisper.timing")
    vars(timing)["add_word_timestamps"] = None
    sys.modules.setdefault(timing.__name__, timing)


class Whisper:
    def __init__(self, path: str) -> None:
        skip_word_timings()
        self._path = path
        self._heard: set[str] = set()  # languages the user speaks

    def transcribe(self, audio: Audio, language: str) -> str:
        far, limit = far_stretches(audio)
        parts = pieces(without(audio, far))
        seen = self._encode(parts[0])
        if not language:
            language, sure = self._language(seen)
            if sure:
                self._heard.add(language)
        strangers = [
            s for s in far if not self._mine(audio[slice(*s)], language)
        ]
        if strangers != far:  # the user leaned back
            parts = pieces(without(audio, strangers))
            seen = self._encode(parts[0])
        texts = [self._part(parts[0], seen, language, limit)]
        texts += [
            self._part(part, self._encode(part), language, limit)
            for part in parts[1:]
        ]
        return " ".join(texts).strip()

    def _language(self, seen: tuple[Any, Any]) -> tuple[str, bool]:
        """The language spoken and whether that is certain.

        If not, one the user spoke before is more likely: people nearby can
        make Russian look like Greek, and a word or two like Portuguese.
        """
        model, features = seen
        _, odds = model.detect_language(features)
        best = max(odds, key=odds.get)
        sure = odds[best] >= 0.9
        if self._heard and not sure:
            best = max(self._heard, key=odds.get)
        return best, sure

    def _mine(self, audio: Audio, language: str) -> bool:
        """Whether a quiet stretch is in a language the user speaks."""
        if is_silent(audio):
            return False
        model, features = self._encode(audio[:LONGEST])
        _, odds = model.detect_language(features)
        return max(odds, key=odds.get) in self._heard | {language}

    def _part(
        self, audio: Audio, seen: tuple[Any, Any], language: str, limit: float
    ) -> str:
        """Up to 30 s, in one pass unless the result looks wrong."""
        result, heard_until = self._decode(*seen, language, True)
        # The first two are the library's own limits for trying again.
        looping = result.compression_ratio > 2.4
        unsure = result.avg_logprob < -1
        rest = audio[int(heard_until * RATE) + RATE // 2 :]
        missed = loudness(rest).max(initial=0) >= max(limit, SILENCE)
        if not (looping or unsure or missed):
            return without_inventions(str(result.text).strip(), audio)
        import mlx_whisper

        # Left alone, the library goes on to temperature 1. There Whisper
        # makes up words such as "framedями".
        again = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self._path,
            language=language,
            temperature=(0.0, 0.2, 0.4),
            condition_on_previous_text=False,
        )
        text = collapse_loops(str(again["text"])).strip()
        return without_inventions(text, audio)

    def live(self, language: str) -> Live:
        return LiveText(lambda audio: self._quick(audio, language))

    def _quick(self, audio: Audio, language: str) -> str:
        """One pass for Live text, up to 30 s of audio."""
        seen = self._encode(audio)
        language = language or self._language(seen)[0]
        result, _ = self._decode(*seen, language, False)
        text = collapse_loops(str(result.text)).strip()
        return without_inventions(text, audio)

    def _encode(self, audio: Audio) -> tuple[Any, Any]:
        import mlx.core as mx
        from mlx_whisper.audio import (
            N_FRAMES,
            N_SAMPLES,
            log_mel_spectrogram,
            pad_or_trim,
        )
        from mlx_whisper.transcribe import ModelHolder

        model = ModelHolder.get_model(self._path, mx.float16)
        mel = log_mel_spectrogram(
            audio, n_mels=model.dims.n_mels, padding=N_SAMPLES
        )
        mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        return model, model.encoder(mel[None])[0]

    def _decode(
        self, model: Any, features: Any, language: str, timestamps: bool
    ) -> tuple[Any, float]:
        """The result and up to which second Whisper heard the audio."""
        from mlx_whisper.decoding import DecodingOptions, decode
        from mlx_whisper.tokenizer import get_tokenizer

        options = DecodingOptions(
            language=language, without_timestamps=not timestamps
        )
        result = decode(model, features, options)
        first = get_tokenizer(
            model.is_multilingual, num_languages=model.num_languages
        ).timestamp_begin
        times = [(t - first) * 0.02 for t in result.tokens if t >= first]
        return result, max(times, default=0.0)

    def close(self) -> None:
        from mlx_whisper.transcribe import ModelHolder

        ModelHolder.model = None


class Parakeet:
    def __init__(self, path: str) -> None:
        from parakeet_mlx import from_pretrained

        self._model: Any = from_pretrained(path)

    def transcribe(self, audio: Audio, language: str) -> str:
        return " ".join(self._run(part) for part in pieces(audio)).strip()

    def _run(self, audio: Audio) -> str:
        import mlx.core as mx
        from parakeet_mlx.audio import get_logmel

        mel = get_logmel(mx.array(audio), self._model.preprocessor_config)
        return str(self._model.generate(mel)[0].text).strip()

    def live(self, language: str) -> Live:
        return LiveText(self._run)

    def close(self) -> None:
        self._model = None


class GigaAM:
    def __init__(self, path: str) -> None:
        from gigaam_mlx import load_model

        self._model: Any
        self._model, self._tokenizer = load_model("rnnt", repo_id=path)

    def transcribe(self, audio: Audio, language: str) -> str:
        # The streaming mode gives the same text as Live text showed, and
        # writes English terms in Russian speech better than one full pass.
        stream = self._model.create_stream(self._tokenizer)
        text = stream.transcribe_partial(audio) or ""
        return str(text + (stream.flush() or "")).strip()

    def live(self, language: str) -> Live:
        stream = self._model.create_stream(self._tokenizer)
        return StreamText(stream.transcribe_partial)

    def close(self) -> None:
        self._model = None


ENGINES: dict[str, Callable[[str], Engine]] = {
    "whisper": Whisper,
    "gigaam": GigaAM,
    "parakeet": Parakeet,
}


def load(key: str, path: str) -> Engine:
    """Load a Speech model and run it once, so the first Dictation is fast."""
    import mlx.core as mx

    mx.set_cache_limit(SPARE_MEMORY)
    engine = ENGINES[key](path)
    engine.transcribe(np.zeros(RATE, np.float32), "")
    return engine


def unload(engine: Engine) -> None:
    import gc

    import mlx.core as mx

    engine.close()
    gc.collect()
    mx.clear_cache()
