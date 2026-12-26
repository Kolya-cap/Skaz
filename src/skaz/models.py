"""Model catalog: which Speech models exist, and getting them on disk.

The only module that goes online (ADR 0002), and only from download().
"""

import io
import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Read by huggingface_hub when it is imported.
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
# Cancelling a download hangs in the Xet transfer; plain HTTP stops at once.
os.environ["HF_HUB_DISABLE_XET"] = "1"

# The server suggests an HF_TOKEN on every download. The models are public
# and need none, and the message looks like an error.
logging.getLogger("huggingface_hub.utils._http").addFilter(
    lambda record: "HF_TOKEN" not in record.getMessage()
)

FILES = ["*.json", "*.safetensors", "*.model"]


@dataclass(frozen=True)
class SpeechModel:
    key: str
    name: str
    about: str
    languages: str
    size: int  # bytes to download
    repo: str
    revision: str  # pinned, so a changed upload cannot reach users
    picks_language: bool = False  # can be told the Dictation language


CATALOG = {
    m.key: m
    for m in (
        SpeechModel(
            key="whisper",
            name="Whisper large-v3-turbo",
            about="Most accurate, best with English terms. By OpenAI, MIT.",
            languages="About 99 languages",
            size=1_610_000_000,
            repo="mlx-community/whisper-large-v3-turbo",
            revision="a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb",
            picks_language=True,
        ),
        SpeechModel(
            key="gigaam",
            name="GigaAM v4",
            about="Live text word by word, very fast. By Sber, MIT.",
            languages="Russian, English",
            size=480_000_000,
            repo="aystream/GigaAM-v4-e2e-rnnt-mlx",
            revision="d9bf6960e5987a19fc4d4b60544b61c509f4b6e4",
        ),
        SpeechModel(
            key="parakeet",
            name="Parakeet TDT 0.6B v3",
            about="Fast, many European languages. By NVIDIA, CC-BY-4.0.",
            languages="25 languages, with Greek, Slovak, Russian, English",
            size=2_510_000_000,
            repo="mlx-community/parakeet-tdt-0.6b-v3",
            revision="ed2b7e8c15f9aaa0b5772e2efb986255eaef7e15",
        ),
    )
}


class DownloadCancelledError(Exception):
    pass


class DiskFullError(Exception):
    pass


def find(model: SpeechModel) -> str | None:
    """Folder of a fully downloaded model, without going online."""
    from huggingface_hub import snapshot_download

    try:
        return snapshot_download(
            model.repo,
            revision=model.revision,
            allow_patterns=FILES,
            local_files_only=True,
        )
    except FileNotFoundError:
        return None


def download(
    model: SpeechModel,
    progress: Callable[[float], None],
    cancelled: Callable[[], bool],
) -> str:
    """Download a model and return its folder."""
    from huggingface_hub import constants, snapshot_download
    from tqdm.auto import tqdm

    cache = Path(constants.HF_HUB_CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(cache).free < model.size * 1.1:
        raise DiskFullError(
            f"Not enough disk space: {gigabytes(model)} needed."
        )

    class Progress(tqdm):  # type: ignore[misc]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs["disable"] = False
            kwargs["file"] = io.StringIO()  # draw nothing
            super().__init__(*args, **kwargs)

        def update(self, n: float | None = 1) -> Any:
            if cancelled():
                raise DownloadCancelledError
            shown = super().update(n)
            if self.unit == "B":
                progress(min(self.n / model.size, 1.0))
            return shown

    return snapshot_download(
        model.repo,
        revision=model.revision,
        allow_patterns=FILES,
        tqdm_class=Progress,
    )


def delete(model: SpeechModel) -> None:
    from huggingface_hub import scan_cache_dir

    scan_cache_dir().delete_revisions(model.revision).execute()


def gigabytes(model: SpeechModel) -> str:
    return f"{model.size / 1e9:.1f} GB"
