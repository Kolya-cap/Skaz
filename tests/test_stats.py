from pathlib import Path

from skaz.stats import Entry, Stats, summarize


def entry(model: str, wait: float, outcome: str = "copied") -> Entry:
    return Entry("2026-12-26", model, 10.0, wait, outcome)


def test_summary_groups_by_model_and_ignores_failed_waits() -> None:
    rows = summarize(
        [
            entry("gigaam", 0.1),
            entry("whisper", 0.5),
            entry("whisper", 0.7),
            entry("whisper", 0.6),
            entry("whisper", 9.0, "failed"),
            entry("whisper", 9.0, "nothing"),
        ]
    )
    assert [r.model for r in rows] == ["whisper", "gigaam"]
    top = rows[0]
    assert (top.dictations, top.speech, top.wait) == (5, 50.0, 0.6)
    assert (top.nothing, top.failed) == (1, 1)


def test_survives_a_restart_and_a_broken_line(tmp_path: Path) -> None:
    path = tmp_path / "Skaz" / "stats.jsonl"
    Stats(path).add(entry("whisper", 0.5))
    with path.open("a") as f:
        f.write('{"day": "2026-\n')
    Stats(path).add(entry("whisper", 0.7))
    assert [e.wait for e in Stats(path).entries()] == [0.5, 0.7]
    Stats(path).clear()
    assert Stats(path).entries() == []
