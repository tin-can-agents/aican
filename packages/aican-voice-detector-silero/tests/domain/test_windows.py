from aican_voice_detector_silero.domain.windows import whole


def test_the_samples_of_an_unfinished_window_are_left_for_later() -> None:
    assert whole(1200) == 1024


def test_the_samples_of_whole_windows_are_all_taken() -> None:
    assert whole(1024) == 1024


def test_nothing_is_taken_before_the_first_window_is_whole() -> None:
    assert whole(511) == 0
