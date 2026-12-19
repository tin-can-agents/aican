from aican_telemetry_sink_opentelemetry.domain.severities import Severity, kept
from hypothesis import given
from hypothesis import strategies as st

SEVERITIES = st.sampled_from(Severity)


@given(SEVERITIES)
def test_every_severity_is_kept_at_the_lowest_minimum(severity: Severity) -> None:
    assert kept(severity, Severity.TRACE)


@given(SEVERITIES, SEVERITIES)
def test_a_severity_is_kept_exactly_when_it_is_not_below_the_minimum(severity: Severity, minimum: Severity) -> None:
    assert kept(severity, minimum) == (severity.value >= minimum.value)
