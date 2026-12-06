import pytest
from aican_acknowledgement_claude_code.settings import ClaudeCodeSettings, Wording
from pydantic import ValidationError


def test_claude_code_writes_the_acknowledgements_with_haiku_by_default() -> None:
    assert (ClaudeCodeSettings().model, ClaudeCodeSettings().effort) == ("haiku", "low")


def test_the_words_of_a_stop_or_an_end_keep_the_fallbacks_acknowledgement_by_default() -> None:
    assert ClaudeCodeSettings().routed == ["stop", "end"]


def test_an_acknowledgement_model_read_as_an_option_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="model"):
        _ = ClaudeCodeSettings(model="--dangerously-skip-permissions")


def test_every_setting_has_a_description() -> None:
    assert [name for name, field in ClaudeCodeSettings.model_fields.items() if not field.description] == []


def test_a_language_may_give_no_wording() -> None:
    assert Wording.model_validate({"sentences": {}}) == Wording()
