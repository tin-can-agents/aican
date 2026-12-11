from array import array

from aican_transport_pipewire.domain.samples import to_floats, to_pcm


def floats(*values: float) -> bytes:
    return array("f", values).tobytes()


def test_floats_become_samples_clipped_to_their_range() -> None:
    assert to_pcm(floats(0.5, 2.0, -2.0)) == array("h", [16384, 32767, -32768]).tobytes()


def test_samples_become_floats() -> None:
    assert to_floats(array("h", [16384, -32768]).tobytes()) == floats(0.5, -1.0)
