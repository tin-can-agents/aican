from aican_audio.domain.limiting import drained, limiting_filters, lookahead, owed_after


def test_the_limiter_works_on_a_sound_four_times_oversampled_under_its_ceiling() -> None:
    assert limiting_filters(-20.0, 48000) == (
        ("aresample", "192000"),
        ("alimiter", "limit=0.1:attack=5:release=50:level=disabled"),
        ("aresample", "48000"),
    )


def test_the_limiter_looks_five_milliseconds_ahead() -> None:
    assert lookahead(48000) == 240


def test_the_lookahead_is_a_whole_number_of_samples() -> None:
    assert lookahead(44100) == 220


def test_a_sound_owes_the_whole_delay() -> None:
    assert owed_after(heard=True, owed=10, size=4, delayed=100) == 100


def test_a_frame_without_sound_pays_its_size_of_what_is_owed() -> None:
    assert owed_after(heard=False, owed=10, size=4, delayed=100) == 6


def test_nothing_heard_and_nothing_owed_is_drained() -> None:
    assert drained(heard=False, owed=0)


def test_something_still_owed_is_not_drained() -> None:
    assert not drained(heard=False, owed=1)


def test_a_sound_heard_is_not_drained() -> None:
    assert not drained(heard=True, owed=0)
