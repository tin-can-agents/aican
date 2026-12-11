from aican_turn_detector_silence.implementation.silence.detector import Silence


def test_it_asks_for_no_early_judgement() -> None:
    silence = Silence()
    assert (silence.short_pause, silence.unfinished_silence, silence.threshold) == (None, None, None)


def test_it_tells_the_telemetry_that_smart_turn_is_off() -> None:
    assert Silence().attributes == {"aican.hearing.smart_turn": False}


def test_it_never_finds_a_turn_finished() -> None:
    assert Silence().probability(bytes(1920), 48000) == 0.0
