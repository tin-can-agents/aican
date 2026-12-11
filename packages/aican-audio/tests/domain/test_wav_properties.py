from aican_audio.domain.wav import Encoding, UnsupportedWidth, encoding_of
from hypothesis import given
from hypothesis import strategies as st

SUPPORTED = st.sampled_from([1, 2, 4])


def bytes_of(found: Encoding | UnsupportedWidth) -> int | None:
    match found:
        case Encoding(sample_type=sample_type):
            return int(sample_type.removeprefix("u").removeprefix("int")) // 8
        case UnsupportedWidth():
            return None


def full_scale_of(found: Encoding | UnsupportedWidth) -> float | None:
    match found:
        case Encoding(full_scale=full_scale):
            return full_scale
        case UnsupportedWidth():
            return None


@given(st.integers().filter(lambda width: width not in {1, 2, 4}))
def test_any_other_width_is_refused_with_its_width(width: int) -> None:
    assert encoding_of(width) == UnsupportedWidth(width=width)


@given(SUPPORTED)
def test_a_sample_type_is_as_wide_as_the_samples(width: int) -> None:
    assert bytes_of(encoding_of(width)) == width


@given(SUPPORTED)
def test_full_scale_is_half_the_range_of_the_sample_type(width: int) -> None:
    assert full_scale_of(encoding_of(width)) == 2.0 ** (width * 8 - 1)
