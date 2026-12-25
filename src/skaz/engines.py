"""Running the Speech models, all on MLX (ADR 0003).

MLX arrays belong to the thread that made them: load and use an engine in
one thread.
"""

from collections.abc import Callable
from typing import Any, Protocol

import numpy as np

from skaz.dictation import FRAME, Audio, collapse_loops, loudness
from skaz.live import RATE, LiveText, StreamText

LONGEST = 30 * RATE  # the most Parakeet gets at once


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
        import mlx_whisper

        result = mlx_whisper.transcribe(
            audio, path_or_hf_repo=self._path, language=language or None
        )
        return collapse_loops(str(result["text"])).strip()

    def live(self, language: str) -> Live:
        return LiveText(lambda audio: self._quick(audio, language))

    def _quick(self, audio: Audio, language: str) -> str:
        """One greedy pass for Live text, up to 30 s of audio.

        About twice as fast as mlx_whisper.transcribe, which encodes the
        audio a second time to detect the language.
        """
        import mlx.core as mx
        from mlx_whisper.audio import (
            N_FRAMES,
            N_SAMPLES,
            log_mel_spectrogram,
            pad_or_trim,
        )
        from mlx_whisper.decoding import DecodingOptions, decode
        from mlx_whisper.transcribe import ModelHolder

        model = ModelHolder.get_model(self._path, mx.float16)
        mel = log_mel_spectrogram(
            audio, n_mels=model.dims.n_mels, padding=N_SAMPLES
        )
        mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        features = model.encoder(mel[None])[0]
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
        options = DecodingOptions(language=language, without_timestamps=True)
        text = str(decode(model, features, options).text)
        return collapse_loops(text).strip()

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
    engine = ENGINES[key](path)
    engine.transcribe(np.zeros(RATE, np.float32), "")
    return engine


def unload(engine: Engine) -> None:
    import gc

    import mlx.core as mx

    engine.close()
    gc.collect()
    mx.clear_cache()
