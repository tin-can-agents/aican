from datetime import UTC, datetime

from aican_recording_files.implementation.clock.wall_clock import wall_clock


def test_the_wall_clock_shifts_the_bridges_clock_to_the_time_of_day() -> None:
    assert (
        wall_clock(lambda: 100.0, lambda: 1_790_000_000.0)(101.5)
        == datetime.fromtimestamp(1_790_000_001.5, tz=UTC).astimezone()
    )
