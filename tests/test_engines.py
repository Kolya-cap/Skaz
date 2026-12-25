import numpy as np

from skaz.engines import ENGINES, LONGEST, pieces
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
