from array import array

from aican_transport_pipewire.domain.samples import to_floats, to_pcm
from hypothesis import given
from hypothesis import strategies as st


@given(st.lists(st.integers(min_value=-(2**15), max_value=2**15 - 1)))
def test_samples_survive_becoming_floats(values: list[int]) -> None:
    pcm = array("h", values).tobytes()
    assert to_pcm(to_floats(pcm)) == pcm


@given(st.lists(st.floats(width=32, min_value=-1e6, max_value=1e6)))
def test_every_float_becomes_one_sample(values: list[float]) -> None:
    assert len(to_pcm(array("f", values).tobytes())) == 2 * len(values)
