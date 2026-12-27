import faulthandler
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from skaz import diagnostics
from skaz.stats import Summary


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """A folder for the log; the hooks of pytest are put back afterwards."""
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(faulthandler, "enable", lambda _: None)
    log = diagnostics._log
    before = list(log.handlers)
    yield tmp_path / "Skaz"
    for handler in log.handlers[len(before) :]:
        log.removeHandler(handler)
        handler.close()


def fail(error: Exception) -> None:
    try:
        raise error
    except Exception as caught:
        diagnostics.record("Test", caught)


def test_only_messages_without_dictated_text_are_kept(folder: Path) -> None:
    diagnostics.start(folder)
    dictated = "привет"
    fail(KeyError(dictated))
    fail(UnicodeEncodeError("ascii", dictated, 0, 1, dictated))
    fail(OSError("disk full"))
    fail(RuntimeError("no memory"))
    report = diagnostics.report([], [], folder)
    assert dictated not in report
    assert "Test: KeyError\n" in report
    assert "in fail" in report
    assert "OSError: disk full" in report
    assert "RuntimeError: no memory" in report


def test_a_crash_shows_up_after_the_next_start(folder: Path) -> None:
    folder.mkdir()
    crash = "Fatal Python error: Aborted\n\nExtension modules: numpy, regex"
    (folder / "crash.log").write_text(crash, "utf-8")
    diagnostics.start(folder)
    report = diagnostics.report([], [], folder)
    assert "crashed the last time\nFatal Python error: Aborted" in report
    assert "regex" not in report
    assert (folder / "crash.log").read_text("utf-8") == ""


def test_report_has_the_facts_but_not_the_name_of_the_user(
    folder: Path,
) -> None:
    rows = [Summary("whisper", 3, 50.0, 0.61, 1, 0)]
    diagnostics.start(folder)
    fail(OSError(f"{Path.home()}/file"))
    report = diagnostics.report(["Apple M1, 16 GB"], rows, folder)
    assert report.startswith("Apple M1, 16 GB\n")
    assert "whisper: 3 Dictations, 50 s spoken, usual wait 0.6 s" in report
    assert "~/file" in report
    assert str(Path.home()) not in report
