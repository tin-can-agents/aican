from aican_telemetry_sink_opentelemetry.domain.moments import nanoseconds


def test_a_second_and_a_half_is_a_billion_and_a_half_nanoseconds() -> None:
    assert nanoseconds(1.5) == 1_500_000_000
