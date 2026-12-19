from pathlib import Path

import pytest
from aican_telemetry_sink_opentelemetry.domain.severities import Severity
from aican_telemetry_sink_opentelemetry.settings import HandedSettings
from pydantic import ValidationError


def test_the_days_kept_are_those_of_the_retention() -> None:
    assert HandedSettings.model_validate({"retention": 3}).days == 3


def test_a_retention_forever_deletes_no_day() -> None:
    assert HandedSettings.model_validate({"retention": "forever"}).days == 0


def test_a_directory_is_chosen_only_when_it_is_given() -> None:
    assert HandedSettings.model_validate({}).chosen_directory is None


def test_the_directory_given_is_the_one_chosen() -> None:
    assert HandedSettings.model_validate({"directory": "/somewhere"}).chosen_directory == Path("/somewhere")


def test_the_events_are_kept_from_the_info_severity_unless_told_otherwise() -> None:
    assert HandedSettings.model_validate({}).minimum is Severity.INFO


def test_the_minimum_severity_given_is_the_one_kept() -> None:
    assert HandedSettings.model_validate({"minimum_severity": "trace"}).minimum is Severity.TRACE


def test_a_severity_outside_those_of_opentelemetry_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = HandedSettings.model_validate({"minimum_severity": "verbose"})
