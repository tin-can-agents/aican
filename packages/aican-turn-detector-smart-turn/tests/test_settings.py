import pytest
from aican_turn_detector_smart_turn.settings import SmartTurnSettings
from pydantic import ValidationError


def test_smart_turn_defaults_to_its_model_at_a_pinned_revision() -> None:
    assert (SmartTurnSettings().model, SmartTurnSettings().file, SmartTurnSettings().revision) == (
        "pipecat-ai/smart-turn-v3",
        "smart-turn-v3.2-cpu.onnx",
        "f766f81d3cfdf7737ac64aad813d91bbfd56bf93",
    )


def test_the_pauses_and_the_threshold_have_their_defaults() -> None:
    settings = SmartTurnSettings()
    assert (settings.short_pause, settings.unfinished_silence, settings.turn_threshold) == (0.2, 2.0, 0.5)


def test_the_model_comes_from_the_settings() -> None:
    settings = SmartTurnSettings.model_validate({"model": "example/turn", "file": "turn.onnx", "revision": "main"})
    assert (settings.model, settings.file, settings.revision) == ("example/turn", "turn.onnx", "main")


def test_an_unfinished_turn_waits_longer_than_the_short_pause() -> None:
    with pytest.raises(ValidationError, match="unfinished_silence must be longer than short_pause"):
        _ = SmartTurnSettings(short_pause=0.5, unfinished_silence=0.5)


def test_a_setting_that_does_not_exist_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = SmartTurnSettings.model_validate({"silence": 1.0})


def test_a_number_is_not_taken_for_a_text() -> None:
    with pytest.raises(ValidationError):
        _ = SmartTurnSettings.model_validate({"file": 1})
