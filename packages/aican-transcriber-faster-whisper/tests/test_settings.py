import pytest
from aican_transcriber_faster_whisper.settings import FasterWhisperSettings
from pydantic import ValidationError


def test_the_model_is_large_v3_turbo_by_default() -> None:
    assert FasterWhisperSettings().model == "large-v3-turbo"


def test_the_model_follows_its_latest_revision_by_default() -> None:
    assert FasterWhisperSettings().revision is None


def test_the_device_and_the_precision_are_chosen_by_the_library_by_default() -> None:
    assert (FasterWhisperSettings().device, FasterWhisperSettings().compute_type) == ("auto", "default")


def test_the_model_and_its_revision_come_from_the_settings() -> None:
    settings = FasterWhisperSettings.model_validate({"model": "large-v3", "revision": "v1"})
    assert (settings.model, settings.revision) == ("large-v3", "v1")


def test_a_device_the_library_does_not_know_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = FasterWhisperSettings.model_validate({"device": "tpu"})


def test_a_setting_that_does_not_exist_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = FasterWhisperSettings.model_validate({"beam_size": 5})
