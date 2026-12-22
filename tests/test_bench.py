from skaz.bench import GROUPS, load_phrases, word_errors


def test_case_and_punctuation_are_ignored() -> None:
    assert word_errors("Привет, мир!", "привет мир") == (0, 2)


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
