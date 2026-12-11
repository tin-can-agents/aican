from aican_tool_sound.audio import WIDTH
from aican_tool_sound_pipewire.domain.framing import whole
from hypothesis import given
from hypothesis import strategies as st


@given(st.binary(max_size=1), st.binary())
def test_no_byte_is_lost(rest: bytes, chunk: bytes) -> None:
    assert b"".join(whole(rest, chunk)) == rest + chunk


@given(st.binary(max_size=1), st.binary())
def test_only_whole_samples_pass(rest: bytes, chunk: bytes) -> None:
    assert len(whole(rest, chunk)[0]) % WIDTH == 0


@given(st.binary(max_size=1), st.binary())
def test_less_than_a_sample_is_kept(rest: bytes, chunk: bytes) -> None:
    assert len(whole(rest, chunk)[1]) < WIDTH
