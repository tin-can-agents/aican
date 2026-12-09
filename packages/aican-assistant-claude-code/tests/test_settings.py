from pathlib import Path

import pytest
from aican_assistant_claude_code.settings import ClaudeCodeSettings
from pydantic import ValidationError


def validated(**section: object) -> ClaudeCodeSettings:
    return ClaudeCodeSettings.model_validate(section)


def test_every_setting_has_a_description() -> None:
    assert [name for name, field in ClaudeCodeSettings.model_fields.items() if not field.description] == []


def test_no_claude_code_process_is_known_by_default() -> None:
    assert validated().claude_pid is None


def test_the_claude_code_process_is_read_from_the_text_of_a_variable() -> None:
    assert validated(claude_pid="4242").claude_pid == 4242


def test_the_wait_is_read_from_the_text_of_a_variable() -> None:
    assert validated(unanswered_after="4").unanswered_after == 4.0


def test_the_files_are_read_from_their_paths_as_text() -> None:
    settings = validated(
        stop_flag="/run/stop",
        spoken_flag="/run/spoken",
        result_flag="/run/result",
        activity_socket="/run/a.sock",
        instructions_file="/etc/voice.md",
    )
    files = (settings.stop_flag, settings.spoken_flag, settings.result_flag, settings.activity_socket)
    assert (*files, settings.instructions_file) == (
        Path("/run/stop"),
        Path("/run/spoken"),
        Path("/run/result"),
        Path("/run/a.sock"),
        Path("/etc/voice.md"),
    )


def test_the_spoken_flag_lies_beside_the_stop_flag_by_default() -> None:
    assert validated().spoken_flag == validated().stop_flag.with_name("spoken")


def test_the_result_flag_lies_beside_the_stop_flag_by_default() -> None:
    assert validated().result_flag == validated().stop_flag.with_name("result")


def test_claude_code_chooses_its_own_models_by_default() -> None:
    assert (validated().model, validated().subagent_model) == (None, None)


def test_claude_code_is_said_not_to_answer_after_ten_seconds_by_default() -> None:
    assert validated().unanswered_after == 10.0


def test_the_wait_for_claude_code_to_answer_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="unanswered_after"):
        _ = validated(unanswered_after=0.0)


def test_a_model_with_a_longer_context_is_accepted() -> None:
    assert validated(model="opus[1m]").model == "opus[1m]"


def test_an_empty_model_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="model"):
        _ = validated(model="")


def test_a_model_that_could_be_read_as_an_option_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="subagent_model"):
        _ = validated(subagent_model="--dangerously-skip-permissions")
