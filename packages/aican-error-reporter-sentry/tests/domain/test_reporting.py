from aican_error_reporter_sentry.domain.reporting import reporting


def test_a_dsn_sends_the_errors_to_sentry() -> None:
    assert reporting("https://key@sentry.example.org/1").destination == "Sentry"


def test_without_a_dsn_the_errors_go_nowhere() -> None:
    assert reporting(None).destination is None


def test_an_empty_dsn_sends_the_errors_nowhere() -> None:
    assert reporting("").destination is None
