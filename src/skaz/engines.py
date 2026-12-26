"""Running the Speech models, all on MLX (ADR 0003).

MLX arrays belong to the thread that made them: load and use an engine in
one thread.
"""

from collections.abc import Callable
from typing import Any, Protocol

import numpy as np

from skaz.dictation import (
    FRAME,
    Audio,
    collapse_loops,
    is_silent,
    loudness,
)
from skaz.live import RATE, LiveText, StreamText

LONGEST = 30 * RATE  # the most Parakeet gets at once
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


class Whisper:
    def __init__(self, path: str) -> None:
        self._path = path
        self._heard: set[str] = set()  # languages the user speaks

    def transcribe(self, audio: Audio, language: str) -> str:
        if len(audio) <= 30 * RATE:
            text = self._short(audio, language)
            if text is not None:
                return text
        import mlx_whisper

        result = mlx_whisper.transcribe(
            audio, path_or_hf_repo=self._path, language=language or None
        )
        return collapse_loops(str(result["text"])).strip()

    def _short(self, audio: Audio, language: str) -> str | None:
        """Up to 30 s in one pass, or None if the result looks wrong.

        Twice as fast as mlx_whisper.transcribe, which encodes the audio a
        second time to detect the language.
        """
        model, features = self._encode(audio)
        if not language:
            _, odds = model.detect_language(features)
            language = max(odds, key=odds.get)
        result, heard_until = self._decode(model, features, language, True)
        # The first two are the library's own limits for trying again.
        looping = result.compression_ratio > 2.4
        unsure = result.avg_logprob < -1
        rest = audio[int(heard_until * RATE) :]
        if looping or unsure or not is_silent(rest[RATE // 2 :]):
            return None
        return str(result.text).strip()

    def live(self, language: str) -> Live:
        return LiveText(lambda audio: self._quick(audio, language))

    def _quick(self, audio: Audio, language: str) -> str:
        """One pass for Live text, up to 30 s of audio."""
        model, features = self._encode(audio)
        if not language:
            _, odds = model.detect_language(features)
            # A word or two is too little to tell: Russian came out as
            # Portuguese. Choose among languages heard before.
            if len(audio) < 3 * RATE and self._heard:
                language = max(self._heard, key=odds.get)
            else:
                language = max(odds, key=odds.get)
                if len(audio) >= 3 * RATE:
                    self._heard.add(language)
        result, _ = self._decode(model, features, language, False)
        return collapse_loops(str(result.text)).strip()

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
