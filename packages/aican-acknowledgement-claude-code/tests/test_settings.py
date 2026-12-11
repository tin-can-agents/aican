import pytest
from aican_acknowledgement_claude_code.domain.session import ClaudeCodeSetup
from aican_acknowledgement_claude_code.settings import GRACE, ClaudeCodeSettings, Wording, own, setup_of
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


def test_the_claude_code_setup_takes_the_settings_and_the_wording_of_the_language() -> None:
    settings = ClaudeCodeSettings(model="sonnet", timeout=10.0, warm_up_timeout=20.0)
    assert setup_of(settings, Wording(prompt="Acknowledge.", warm_up="Hello.")) == ClaudeCodeSetup(
        executable="claude",
        model="sonnet",
        effort="low",
        prompt="Acknowledge.",
        warm_up="Hello.",
        turns=5,
        timeout=10.0,
        warm_up_timeout=20.0,
        retry=30.0,
        grace=GRACE,
    )


def test_a_language_without_a_prompt_gives_no_claude_code_setup() -> None:
    assert setup_of(ClaudeCodeSettings(), Wording(warm_up="Hello.")) is None


def test_a_language_without_a_warm_up_gives_no_claude_code_setup() -> None:
    assert setup_of(ClaudeCodeSettings(), Wording(prompt="Acknowledge.")) is None


def test_its_own_settings_are_told_apart_from_what_the_bridge_hands_over() -> None:
    assert own({"wait": 1.0, "sentences": {}, "prompt": "Acknowledge.", "warm_up": "Hello."}) == {"wait": 1.0}
