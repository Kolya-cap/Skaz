from importlib import import_module
from importlib.util import find_spec

import numpy as np
import pytest

from skaz.engines import ENGINES, LONGEST, pieces, skip_word_timings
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


@pytest.mark.skipif(
    find_spec("mlx_whisper") is None, reason="Apple Silicon only"
)
def test_whisper_loads_without_the_packages_skaz_leaves_out() -> None:
    skip_word_timings()
    import_module("mlx_whisper")
