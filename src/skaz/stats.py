"""Stats: numbers about past Dictations, kept only on this computer.

One JSON line per Dictation. Never put Transcript text here (AGENTS.md).
"""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median


@dataclass
class Entry:
    day: str  # 2026-12-26
    model: str
    speech: float  # seconds spoken
    wait: float  # seconds from the end of speech to the clipboard
    outcome: str  # copied, nothing or failed


@dataclass
class Summary:
    model: str
    dictations: int
    speech: float  # seconds in total
    wait: float  # seconds, median of the copied ones
    nothing: int
    failed: int


class Stats:
    def __init__(self, path: Path) -> None:
        self.path = path

    def add(self, entry: Entry) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        with os.fdopen(os.open(self.path, flags, 0o600), "a") as f:
            f.write(json.dumps(asdict(entry)) + "\n")

    def entries(self) -> list[Entry]:
        try:
            lines = self.path.read_text("utf-8").splitlines()
        except OSError:
            return []
        found = []
        for line in lines:
            try:
                found.append(Entry(**json.loads(line)))
            except (ValueError, TypeError):
                continue  # a line cut off by a crash
        return found

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


def summarize(entries: list[Entry]) -> list[Summary]:
    """One Summary per Speech model, the most used first."""
    groups: dict[str, list[Entry]] = {}
    for entry in entries:
        groups.setdefault(entry.model, []).append(entry)
    rows = []
    for model, group in groups.items():
        outcomes = [e.outcome for e in group]
        waits = [e.wait for e in group if e.outcome == "copied"]
        rows.append(
            Summary(
                model=model,
                dictations=len(group),
                speech=sum(e.speech for e in group),
                wait=median(waits) if waits else 0.0,
                nothing=outcomes.count("nothing"),
                failed=outcomes.count("failed"),
            )
        )
    return sorted(rows, key=lambda r: -r.dictations)
