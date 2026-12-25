"""History: the most recent Transcripts, kept only on this computer."""

import json
import os
from pathlib import Path

LIMIT = 10


class History:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.items: list[str] = []
        try:
            data = json.loads(path.read_text("utf-8"))
            self.items = [str(item) for item in data][:LIMIT]
        except (OSError, ValueError, TypeError):
            pass

    def add(self, text: str) -> None:
        """Put a Transcript first; a repeat moves up instead of doubling."""
        others = [item for item in self.items if item != text]
        self.items = [text, *others][:LIMIT]
        self._save()

    def clear(self) -> None:
        self.items = []
        self.path.unlink(missing_ok=True)

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        # Readable by the owner only; replaced in one step so a crash
        # never leaves half a file.
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        with os.fdopen(
            os.open(temp, flags, 0o600), "w", encoding="utf-8"
        ) as f:
            json.dump(self.items, f, ensure_ascii=False)
        temp.replace(self.path)
