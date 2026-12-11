from aican_error_reporter_sentry.domain.reporting import reporting
from hypothesis import given
from hypothesis import strategies as st


@given(st.text(min_size=1))
def test_whatever_the_dsn_the_destination_never_shows_it(dsn: str) -> None:
    assert reporting(dsn).destination == "Sentry"
