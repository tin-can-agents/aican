from aican_audio.domain.wav import Encoding, UnsupportedWidth, encoding_of


def test_one_byte_samples_are_unsigned_around_their_middle() -> None:
    assert encoding_of(1) == Encoding(sample_type="uint8", center=128.0, full_scale=128.0)


def test_two_byte_samples_are_signed() -> None:
    assert encoding_of(2) == Encoding(sample_type="int16", center=0.0, full_scale=32768.0)


def test_four_byte_samples_are_signed() -> None:
    assert encoding_of(4) == Encoding(sample_type="int32", center=0.0, full_scale=2147483648.0)


def test_three_byte_samples_are_refused_with_their_width() -> None:
    assert encoding_of(3) == UnsupportedWidth(width=3)
