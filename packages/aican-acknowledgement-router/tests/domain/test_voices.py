from aican_acknowledgement_router.domain.voices import with_voice


def test_the_first_voice_is_kept_alone() -> None:
    assert with_voice({}, live="first", fingerprint="first", pools=1) == {"first": 1}


def test_the_live_voice_is_kept_while_another_is_prepared() -> None:
    assert with_voice({"first": 1}, live="first", fingerprint="second", pools=2) == {"first": 1, "second": 2}


def test_a_voice_that_is_neither_live_nor_prepared_is_forgotten() -> None:
    assert with_voice({"first": 1, "second": 2}, live="first", fingerprint="third", pools=3) == {"first": 1, "third": 3}


def test_a_voice_prepared_again_takes_its_new_clips() -> None:
    assert with_voice({"first": 1}, live="first", fingerprint="first", pools=2) == {"first": 2}
