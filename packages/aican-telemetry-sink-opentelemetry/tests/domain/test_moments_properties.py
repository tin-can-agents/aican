from aican_telemetry_sink_opentelemetry.domain.moments import nanoseconds
from hypothesis import given
from hypothesis import strategies as st

SECONDS = st.integers(min_value=0, max_value=1_000_000)


@given(SECONDS, SECONDS)
def test_whole_seconds_added_add_their_nanoseconds(first: int, second: int) -> None:
    assert nanoseconds(first + second) == nanoseconds(first) + nanoseconds(second)
