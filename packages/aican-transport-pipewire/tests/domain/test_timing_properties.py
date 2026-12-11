from aican_transport_pipewire.domain.timing import samples_wanted, started
from hypothesis import given
from hypothesis import strategies as st

SAMPLES = st.integers(min_value=0, max_value=96_000)
BUFFERS = st.integers(min_value=0, max_value=1000)
FRAMES = st.integers(min_value=0, max_value=2**32 - 1)


@given(SAMPLES, BUFFERS, SAMPLES)
def test_what_is_pulled_is_a_whole_number_of_blocks(period: int, buffer: int, level: int) -> None:
    assert samples_wanted(period=period, buffer=buffer, level=level) % 480 == 0


@given(SAMPLES, BUFFERS, SAMPLES)
def test_what_is_pulled_fills_the_sound_ahead(period: int, buffer: int, level: int) -> None:
    assert level + samples_wanted(period=period, buffer=buffer, level=level) >= period + buffer * 48


@given(st.floats(min_value=0.0, max_value=1e6), FRAMES, FRAMES)
def test_no_cycle_starts_later_than_now(now: float, frame_time: int, frame: int) -> None:
    assert started(now, frame_time=frame_time, frame=frame) <= now
