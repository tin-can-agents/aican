from aican_speech_openai.domain.clips import clip_name, keyed, stale

FIRST = "a" * 64 + ".pcm"
SECOND = "b" * 64 + ".pcm"
THIRD = "c" * 64 + ".pcm"


def test_a_sentence_is_keyed_by_the_voice_that_says_it() -> None:
    assert keyed("fr_female", "All right.") == "fr_female\nAll right."


def test_a_clip_is_named_by_its_digest() -> None:
    assert clip_name("ab12") == "ab12.pcm"


def test_the_clips_not_asked_for_are_stale_in_order() -> None:
    assert stale([THIRD, SECOND, FIRST], frozenset({SECOND})) == (FIRST, THIRD)


def test_a_file_that_is_not_a_clip_is_never_stale() -> None:
    assert stale(["notes.txt", "a" * 63 + ".pcm", "A" * 64 + ".pcm", FIRST + ".bak"], frozenset()) == ()
