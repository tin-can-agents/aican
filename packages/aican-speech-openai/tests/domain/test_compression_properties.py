import pytest
from aican_speech_openai.domain.compression import Compression, compressing, fingerprint, linear
from hypothesis import given
from hypothesis import strategies as st

LEVELS = st.floats(min_value=-60.0, max_value=60.0)
COMPRESSIONS = st.builds(Compression, threshold=LEVELS, ratio=LEVELS, attack=LEVELS, release=LEVELS, makeup=LEVELS)


@given(LEVELS, LEVELS)
def test_decibels_added_multiply_their_factors(first: float, second: float) -> None:
    assert linear(first + second) == pytest.approx(linear(first) * linear(second))


@given(COMPRESSIONS)
def test_a_compression_always_adds_two_filters_and_its_name(compression: Compression) -> None:
    assert (len(compressing(compression)), fingerprint(compression).strip()) == (2, compression.fingerprint)
