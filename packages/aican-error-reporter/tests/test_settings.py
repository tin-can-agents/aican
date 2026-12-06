from aican_error_reporter.settings import BRICK


def test_the_error_reporters_are_one_brick_of_the_bridge() -> None:
    assert BRICK == "error_reporting"
