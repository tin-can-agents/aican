from pathlib import Path

from aican_telemetry_sink_opentelemetry.settings import HandedSettings


def test_the_days_kept_are_those_of_the_retention() -> None:
    assert HandedSettings.model_validate({"retention": 3}).days == 3


def test_a_retention_forever_deletes_no_day() -> None:
    assert HandedSettings.model_validate({"retention": "forever"}).days == 0


def test_a_directory_is_chosen_only_when_it_is_given() -> None:
    assert HandedSettings.model_validate({}).chosen_directory is None


def test_the_directory_given_is_the_one_chosen() -> None:
    assert HandedSettings.model_validate({"directory": "/somewhere"}).chosen_directory == Path("/somewhere")
