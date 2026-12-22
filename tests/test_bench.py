from pathlib import Path

import pytest

from skaz import bench
from skaz.bench import GROUPS, load_phrases, word_errors


def test_case_and_punctuation_are_ignored() -> None:
    assert word_errors("Привет, мир!", "привет мир") == (0, 2)


def test_dots_and_apostrophes_do_not_split_words() -> None:
    assert word_errors("Let's meet at 3 pm", "Lets meet at 3 p.m.") == (0, 5)


def test_contractions_match_full_forms() -> None:
    assert word_errors("I'll check, it's fine", "I will check it is fine") == (
        0,
        6,
    )


def test_yo_counts_as_ye() -> None:
    assert word_errors("Всё получилось.", "все получилось") == (0, 2)


def test_cyrillic_term_instead_of_latin_is_an_error() -> None:
    assert word_errors("Задеплой в prod", "задеплой в прод") == (1, 3)


def test_substitution_insertion_and_deletion() -> None:
    assert word_errors("a b c d", "a x c d e") == (2, 4)
    assert word_errors("a b c", "a c") == (1, 3)
    assert word_errors("a b", "") == (2, 2)


def test_phrase_ids_are_unique_and_grouped() -> None:
    phrases = load_phrases()
    assert len(phrases) == 20
    assert {i.split("-")[0] for i in phrases} <= set(GROUPS)


def test_unchecked_draft_is_not_a_reference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bench, "SAMPLES_DIR", tmp_path)
    for name in ("free-01", "free-02"):
        (tmp_path / f"{name}.wav").touch()
    (tmp_path / "free-01.txt").write_text("FIX: hello\n", "utf-8")
    (tmp_path / "free-02.txt").write_text("hello\n", "utf-8")
    assert bench.references() == {"free-01": None, "free-02": "hello"}
