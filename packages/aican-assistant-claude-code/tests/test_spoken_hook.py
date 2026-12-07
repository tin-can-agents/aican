import io
import json
from pathlib import Path
from typing import Final, cast

import pytest
from aican_assistant_claude_code.spoken_hook import SPEAKING, main, spoken_answer, spoken_hook_options

REASON: Final = "Say it."
BLOCK: Final = {"decision": "block", "reason": REASON}


def stop(text: str | None, *, continued: bool = False) -> str:
    return json.dumps({"hook_event_name": "Stop", "stop_hook_active": continued, "last_assistant_message": text})


def stop_without_text_field() -> str:
    return json.dumps({"hook_event_name": "Stop", "stop_hook_active": False})


def main_agent_used(tool: str) -> str:
    return json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {"text": "Done."}})


def subagent_used(tool: str) -> str:
    return json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool, "agent_id": "a1", "agent_type": "Explore"})


def answer_to(flag: Path, *events: str) -> list[str | None]:
    return [spoken_answer(event, flag=flag, reason=REASON) for event in events]


def blocked(answer: str | None) -> object:
    return cast("object", json.loads(answer or "null"))


def test_a_turn_that_ends_with_text_it_did_not_say_is_blocked_with_the_reason(tmp_path: Path) -> None:
    assert blocked(*answer_to(tmp_path / "spoken", stop("All tests pass."))) == BLOCK


def test_a_turn_that_said_something_ends(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    assert answer_to(flag, main_agent_used("mcp__voice__reply"), stop("All tests pass.")) == [None, None]


def test_a_turn_that_played_a_file_ends(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    assert answer_to(flag, main_agent_used("mcp__voice__play"), stop("Here it is.")) == [None, None]


def test_a_turn_that_said_goodbye_ends(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    assert answer_to(flag, main_agent_used("mcp__voice__end_session"), stop("Bye.")) == [None, None]


def test_a_turn_without_text_ends_in_silence(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", stop("")) == [None]


def test_a_turn_with_only_blank_text_ends_in_silence(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", stop(" \n")) == [None]


def test_a_turn_whose_text_claude_code_does_not_give_ends(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", stop(None), stop_without_text_field()) == [None, None]


def test_a_stop_that_follows_a_block_always_ends(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", stop("Still unsaid.", continued=True)) == [None]


def test_what_was_said_in_a_turn_does_not_count_for_the_next_one(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    answers = answer_to(flag, main_agent_used("mcp__voice__reply"), stop("Said."), stop("Not said."))
    assert [blocked(answer) for answer in answers] == [None, None, BLOCK]


def test_a_subagent_speaking_does_not_count_for_the_main_agent(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    answers = answer_to(flag, subagent_used("mcp__voice__reply"), stop("Not said."))
    assert [blocked(answer) for answer in answers] == [None, BLOCK]


def test_another_tool_does_not_count_as_speaking(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    answers = answer_to(flag, main_agent_used("mcp__voice__board"), stop("Not said."))
    assert [blocked(answer) for answer in answers] == [None, BLOCK]


def test_another_event_is_left_alone(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", json.dumps({"hook_event_name": "UserPromptSubmit"})) == [None]


def test_speaking_is_remembered_in_a_folder_not_yet_made(tmp_path: Path) -> None:
    flag = tmp_path / "aican" / "spoken"
    _ = answer_to(flag, main_agent_used("mcp__voice__reply"))
    assert flag.exists()


def test_the_end_of_a_turn_forgets_that_it_spoke(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    _ = answer_to(flag, main_agent_used("mcp__voice__reply"), stop("Said."))
    assert not flag.exists()


def test_reply_play_and_end_session_are_the_tools_that_speak() -> None:
    assert frozenset({"mcp__voice__reply", "mcp__voice__play", "mcp__voice__end_session"}) == SPEAKING


def options(home: Path) -> list[str]:
    return ["--spoken-flag", str(home / "spoken"), "--reason", REASON, "--log-file", str(home / "log" / "bridge.log")]


def test_the_hook_takes_its_flag_reason_and_log_file_on_the_command_line(tmp_path: Path) -> None:
    assert vars(spoken_hook_options(options(tmp_path))) == {
        "spoken_flag": tmp_path / "spoken",
        "reason": REASON,
        "log_file": tmp_path / "log" / "bridge.log",
    }


def test_the_hook_needs_the_reason_it_gives() -> None:
    with pytest.raises(SystemExit):
        _ = spoken_hook_options(["--spoken-flag", "/run/spoken", "--log-file", "/var/log/bridge.log"])


def test_the_hook_blocks_an_unsaid_turn_with_the_reason_it_was_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(options(tmp_path), event=io.StringIO(stop("All tests pass.")))
    assert json.loads(capsys.readouterr().out) == BLOCK


def test_the_hook_prints_nothing_when_the_turn_may_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(options(tmp_path), event=io.StringIO(stop("")))
    assert capsys.readouterr().out == ""


def test_the_hook_logs_an_event_it_cannot_read_and_fails(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ValueError, match="Invalid JSON"):
        main(options(tmp_path), event=io.StringIO("not json"))
    assert caplog.messages == ["the spoken hook failed"]
