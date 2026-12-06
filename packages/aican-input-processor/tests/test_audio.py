from aican_input_processor.audio import RATE


def test_the_sound_processed_is_at_the_rate_of_the_bridge() -> None:
    assert RATE == 48000
