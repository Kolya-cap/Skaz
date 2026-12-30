from importlib import import_module
from importlib.util import find_spec
from types import SimpleNamespace

import numpy as np
import pytest

from skaz.engines import (
    ENGINES,
    LONGEST,
    Whisper,
    pieces,
    skip_word_timings,
)
from skaz.live import RATE
from skaz.models import CATALOG


def test_every_model_in_the_catalog_has_an_engine() -> None:
    assert ENGINES.keys() == CATALOG.keys()


def test_long_recordings_are_cut_at_quiet_moments_without_loss() -> None:
    audio = np.full(70 * RATE, 0.1, np.float32)
    audio[27 * RATE : 27 * RATE + 1600] = 0
    parts = pieces(audio)
    assert all(len(p) <= LONGEST for p in parts)
    assert len(parts[0]) == 27 * RATE
    assert np.array_equal(np.concatenate(parts), audio)


def test_noise_gives_no_text(monkeypatch: pytest.MonkeyPatch) -> None:
    result = SimpleNamespace(
        text=" Продолжение следует...", compression_ratio=1, avg_logprob=-0.3
    )
    monkeypatch.setattr(Whisper, "_encode", lambda *_: (None, None))
    monkeypatch.setattr(Whisper, "_decode", lambda *_: (result, 30.0))
    whisper = Whisper("")
    t = np.arange(2 * RATE) / RATE
    voice = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    noise = np.random.default_rng(0).standard_normal(2 * RATE) * 0.02
    for audio, text in ((voice, "Продолжение следует..."), (noise, "")):
        live = whisper.live("ru")
        live.update(audio.astype(np.float32))
        assert whisper.transcribe(audio.astype(np.float32), "ru") == text
        assert f"{live.steady}{live.draft}" == text


@pytest.mark.skipif(
    find_spec("mlx_whisper") is None, reason="Apple Silicon only"
)
def test_whisper_loads_without_the_packages_skaz_leaves_out() -> None:
    skip_word_timings()
    import_module("mlx_whisper")
