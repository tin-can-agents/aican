from aican_speech_openai.domain.samples import whole_samples
from hypothesis import given
from hypothesis import strategies as st


@given(st.binary())
def test_whole_samples_and_the_rest_make_the_piece_again(pcm: bytes) -> None:
    whole, rest = whole_samples(pcm)
    assert (whole + rest, len(whole) % 2, len(rest) < 2) == (pcm, 0, True)
