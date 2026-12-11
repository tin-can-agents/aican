import pytest
from aican_audio_source.audio import AudioAmbiguous, AudioRefused
from aican_audio_source.naming import Named, named, plain


def each(name: str, full: str) -> Named[str]:
    return Named(name=name, full=full, what=full)


LIBRARY = (
    each("Jazz", "playlist Jazz"),
    each("Jazz", "genre Jazz"),
    each("Jazz of the night", "playlist Jazz of the night"),
    each("Été à Paris", "playlist Été à Paris"),
    each("Kind of Blue", "album Kind of Blue by Miles Davis"),
)


@pytest.mark.parametrize("asked", ["Été à Paris", "ete a paris", "  ETE, a_paris! "])
def test_a_name_is_found_whatever_its_case_accents_and_punctuation(asked: str) -> None:
    assert named(asked, LIBRARY) == LIBRARY[3]


def test_a_few_of_the_words_of_a_name_are_enough() -> None:
    assert named("kind blue", LIBRARY) == LIBRARY[4]


def test_a_few_of_the_words_of_the_full_name_are_enough() -> None:
    assert named("blue miles davis", LIBRARY) == LIBRARY[4]


def test_the_same_name_found_twice_is_ambiguous_and_says_both_full_names() -> None:
    assert named("jazz", LIBRARY) == AudioAmbiguous(names=("playlist Jazz", "genre Jazz"))


def test_a_full_name_settles_what_is_ambiguous() -> None:
    assert named("genre jazz", LIBRARY) == LIBRARY[1]


def test_a_whole_name_wins_over_a_name_that_holds_it() -> None:
    assert named("playlist jazz", LIBRARY) == LIBRARY[0]


def test_a_name_that_nothing_bears_is_refused() -> None:
    assert named("rock", LIBRARY) == AudioRefused(reason="nothing is named rock")


def test_a_name_without_a_word_is_refused() -> None:
    assert named(" - ", LIBRARY) == AudioRefused(reason="nothing is named  - ")


def test_a_plain_text_has_neither_case_accent_nor_punctuation() -> None:
    assert plain("L'Été_2024: Vol. 1") == "l ete 2024 vol 1"
