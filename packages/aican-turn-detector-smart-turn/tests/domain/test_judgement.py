from aican_turn_detector_smart_turn.domain.judgement import outlasts


def test_a_silence_longer_than_the_pause_outlasts_it() -> None:
    assert outlasts(2.0, 0.2)


def test_a_silence_as_long_as_the_pause_does_not_outlast_it() -> None:
    assert not outlasts(0.5, 0.5)
