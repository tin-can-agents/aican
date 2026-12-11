from array import array

from aican_transport_pipewire.implementation.jack.playback import Playback


def floats(*values: float) -> bytes:
    return array("f", values).tobytes()


def test_what_is_put_is_taken_in_order_across_chunks() -> None:
    playback = Playback()
    playback.put(floats(0.1, 0.2))
    playback.put(floats(0.3, 0.4))
    assert [playback.take(3), playback.take(3)] == [floats(0.1, 0.2, 0.3), floats(0.4)]


def test_the_level_counts_the_samples_not_yet_taken() -> None:
    playback = Playback()
    playback.put(floats(0.1, 0.2, 0.3))
    _ = playback.take(1)
    assert playback.level == 2


def test_a_discard_drops_what_was_not_taken_and_keeps_what_comes_after() -> None:
    playback = Playback()
    playback.put(floats(0.1, 0.2))
    playback.put(floats(0.3))
    _ = playback.take(1)
    playback.discard()
    playback.put(floats(0.4))
    assert (playback.level, playback.take(4)) == (1, floats(0.4))
