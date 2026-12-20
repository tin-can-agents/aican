from pathlib import Path

from aican_telemetry_sink_opentelemetry.settings import HandedSettings


def test_a_directory_is_chosen_only_when_it_is_given() -> None:
    assert HandedSettings.model_validate({}).chosen_directory is None


def test_the_directory_given_is_the_one_chosen() -> None:
    assert HandedSettings.model_validate({"directory": "/somewhere"}).chosen_directory == Path("/somewhere")
