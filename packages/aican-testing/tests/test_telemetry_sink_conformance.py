from aican_testing.telemetry_sink_conformance import REPORTS


def test_the_suite_tries_each_kind_of_report_once() -> None:
    assert len({type(report) for report in REPORTS}) == len(REPORTS)
