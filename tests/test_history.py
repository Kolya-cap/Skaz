import stat
import sys
from pathlib import Path

import pytest

from skaz.history import LIMIT, History


def test_newest_first_without_doubles_and_limited(tmp_path: Path) -> None:
    history = History(tmp_path / "history.json")
    for i in range(LIMIT + 2):
        history.add(f"text {i}")
    history.add("text 5")
    assert history.items[0] == "text 5"
    assert history.items.count("text 5") == 1
    assert len(history.items) == LIMIT


def test_survives_a_restart_and_clear_removes_the_file(tmp_path: Path) -> None:
    path = tmp_path / "Skaz" / "history.json"
    History(path).add("Привет, мир")
    again = History(path)
    assert again.items == ["Привет, мир"]
    again.clear()
    assert not path.exists()
    assert History(path).items == []


def test_broken_file_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    path.write_text("{not json", "utf-8")
    assert History(path).items == []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_only_the_owner_can_read_the_file(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    History(path).add("secret")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
