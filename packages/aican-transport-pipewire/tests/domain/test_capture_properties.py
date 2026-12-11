from aican_transport_pipewire.domain.capture import Capture, framed
from hypothesis import given
from hypothesis import strategies as st

SAMPLES = st.integers(min_value=0, max_value=2048)
HELD = st.integers(min_value=0, max_value=479)


@given(HELD, SAMPLES, st.integers(min_value=0))
def test_no_sample_is_lost_between_the_frame_and_what_is_held(held: int, samples: int, position: int) -> None:
    before = Capture(pcm=bytes(held * 2), position=position)
    after, frame = framed(before, bytes(samples * 2), position=position + held, at=0.0, rate=48_000)
    assert after.held + (0 if frame is None else len(frame.pcm) // 2) == held + samples


@given(HELD, SAMPLES, st.integers(min_value=0))
def test_less_than_a_block_is_ever_held(held: int, samples: int, position: int) -> None:
    before = Capture(pcm=bytes(held * 2), position=position)
    after, _ = framed(before, bytes(samples * 2), position=position + held, at=0.0, rate=48_000)
    assert after.held < 480
