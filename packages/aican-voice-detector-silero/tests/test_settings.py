import pytest
from aican_voice_detector_silero.settings import DEFAULT_HASH, DEFAULT_URL, SileroSettings
from pydantic import HttpUrl, ValidationError


def test_silero_defaults_to_its_model_at_a_pinned_commit_checked_by_its_hash() -> None:
    assert (SileroSettings().url, SileroSettings().hash) == (HttpUrl(DEFAULT_URL), DEFAULT_HASH)


def test_a_sound_counts_as_voice_from_a_probability_of_one_half_by_default() -> None:
    assert SileroSettings().voice_probability == 0.5


def test_the_model_comes_from_the_settings() -> None:
    settings = SileroSettings.model_validate({"url": "https://models.example.org/vad.onnx", "hash": "sha256:00"})
    assert (str(settings.url), settings.hash) == ("https://models.example.org/vad.onnx", "sha256:00")


def test_a_setting_that_does_not_exist_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = SileroSettings.model_validate({"volume": 1})


def test_a_number_is_not_taken_for_a_hash() -> None:
    with pytest.raises(ValidationError):
        _ = SileroSettings.model_validate({"hash": 1})
