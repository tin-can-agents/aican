import pytest
from aican_tool_sound_pipewire.settings import PipeWireSettings
from pydantic import ValidationError


def test_the_program_is_pw_record_by_default() -> None:
    assert PipeWireSettings().program == "pw-record"


def test_every_output_is_created_by_default_under_the_name_aican() -> None:
    assert (PipeWireSettings().targets, PipeWireSettings().sink) == ({}, "aican")


def test_the_latency_is_twenty_milliseconds_by_default() -> None:
    assert PipeWireSettings().latency == "20ms"


def test_an_output_needs_a_name() -> None:
    with pytest.raises(ValidationError):
        _ = PipeWireSettings(sink="")


def test_an_existing_output_is_taken_for_an_entry_by_its_name() -> None:
    settings = PipeWireSettings.model_validate({"targets": {"alarm": "alsa_output.usb"}})
    assert settings.targets == {"alarm": "alsa_output.usb"}


def test_an_existing_output_for_an_entry_that_does_not_exist_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = PipeWireSettings.model_validate({"targets": {"music": "alsa_output.usb"}})


def test_the_single_target_is_refused_with_its_replacement() -> None:
    with pytest.raises(ValidationError, match=r"pipewire\.target moved to tool_sound\.pipewire\.targets\.programs"):
        _ = PipeWireSettings.model_validate({"target": "alsa_output.usb"})


def test_a_setting_that_does_not_exist_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = PipeWireSettings.model_validate({"volume": 1})


def test_a_number_is_not_taken_for_a_text() -> None:
    with pytest.raises(ValidationError):
        _ = PipeWireSettings.model_validate({"latency": 20})
