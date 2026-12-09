import io
import json
import logging
import sys
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_assistant_claude_code.spoken_hook import (
    SPEAKING,
    TurnFlags,
    main,
    spoken_answer,
    spoken_hook_options,
)

REASON: Final = "Say it."
RESULT_REASON: Final = "Say the result."
BLOCK: Final = {"decision": "block", "reason": REASON}
RESULT_BLOCK: Final = {"decision": "block", "reason": RESULT_REASON}
TASK_NOTIFICATION: Final = (
    "<task-notification>\n<task-id>a1</task-id>\n<status>completed</status>\n"
    '<summary>Agent "Run the tests" finished</summary>\n</task-notification>'
)
HAND_BACK: Final = (
    'Another Claude session sent a message:\n<agent-message from="a1">\n'
    "[Subagent hand-back] All tests pass.\n</agent-message>"
)


def stop(text: str | None, *, continued: bool = False) -> str:
    return json.dumps({"hook_event_name": "Stop", "stop_hook_active": continued, "last_assistant_message": text})


def stop_without_text_field() -> str:
    return json.dumps({"hook_event_name": "Stop", "stop_hook_active": False})


def main_agent_used(tool: str) -> str:
    return json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {"text": "Done."}})


def subagent_used(tool: str) -> str:
    return json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool, "agent_id": "a1", "agent_type": "Explore"})


def prompted(prompt: str) -> str:
    return json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": prompt})


def flags_in(folder: Path) -> TurnFlags:
    return TurnFlags(spoken=folder / "spoken", result=folder / "result")


def answer_to(flag: Path, *events: str) -> list[str | None]:
    flags = TurnFlags(spoken=flag, result=flag.with_name("result"))
    return [spoken_answer(event, flags=flags, reason=REASON, result_reason=RESULT_REASON) for event in events]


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
    assert answer_to(tmp_path / "spoken", json.dumps({"hook_event_name": "SessionEnd"})) == [None]


def test_a_prompt_is_never_answered(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", prompted(TASK_NOTIFICATION), prompted("Hello")) == [None, None]


def test_a_turn_opened_by_the_end_of_a_work_that_said_nothing_is_blocked_even_without_text(tmp_path: Path) -> None:
    answers = answer_to(tmp_path / "spoken", prompted(TASK_NOTIFICATION), stop(None))
    assert [blocked(answer) for answer in answers] == [None, RESULT_BLOCK]


def test_a_turn_opened_by_the_end_of_a_work_that_wrote_text_is_asked_to_say_the_result(tmp_path: Path) -> None:
    answers = answer_to(tmp_path / "spoken", prompted(TASK_NOTIFICATION), stop("All tests pass."))
    assert [blocked(answer) for answer in answers] == [None, RESULT_BLOCK]


def test_a_turn_opened_by_a_subagents_hand_back_that_said_nothing_is_blocked(tmp_path: Path) -> None:
    answers = answer_to(tmp_path / "spoken", prompted(HAND_BACK), stop(""))
    assert [blocked(answer) for answer in answers] == [None, RESULT_BLOCK]


def test_a_turn_opened_by_the_end_of_a_work_that_said_its_result_ends(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    answers = answer_to(flag, prompted(TASK_NOTIFICATION), main_agent_used("mcp__voice__reply"), stop(None))
    assert answers == [None, None, None]


def test_a_turn_opened_by_the_end_of_a_work_ends_in_silence_once_it_was_blocked(tmp_path: Path) -> None:
    answers = answer_to(tmp_path / "spoken", prompted(TASK_NOTIFICATION), stop(None, continued=True))
    assert answers == [None, None]


def test_a_turn_opened_by_the_person_without_text_ends_in_silence(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", prompted("Check whether the tests pass."), stop(None)) == [None, None]


def test_a_work_result_quoted_inside_a_typed_prompt_does_not_open_a_result_turn(tmp_path: Path) -> None:
    prompt = f"What does this mean? {TASK_NOTIFICATION}"
    assert answer_to(tmp_path / "spoken", prompted(prompt), stop(None)) == [None, None]


def test_the_end_of_a_result_turn_forgets_that_it_was_one(tmp_path: Path) -> None:
    answers = answer_to(tmp_path / "spoken", prompted(TASK_NOTIFICATION), stop(None, continued=True), stop(None))
    assert answers == [None, None, None]


def test_a_new_prompt_forgets_the_result_of_a_turn_that_never_stopped(tmp_path: Path) -> None:
    answers = answer_to(tmp_path / "spoken", prompted(TASK_NOTIFICATION), prompted("Hello"), stop(None))
    assert answers == [None, None, None]


def test_a_new_prompt_forgets_what_a_turn_that_never_stopped_said(tmp_path: Path) -> None:
    flag = tmp_path / "spoken"
    answers = answer_to(flag, main_agent_used("mcp__voice__reply"), prompted("Hello"), stop("Not said."))
    assert [blocked(answer) for answer in answers] == [None, None, BLOCK]


def test_a_result_turn_is_remembered_in_a_folder_not_yet_made(tmp_path: Path) -> None:
    flags = flags_in(tmp_path / "aican")
    _ = spoken_answer(prompted(TASK_NOTIFICATION), flags=flags, reason=REASON, result_reason=RESULT_REASON)
    assert flags.result.exists()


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


def options(home: Path, *, level: int = logging.INFO) -> list[str]:
    return [
        "--spoken-flag",
        str(home / "spoken"),
        "--result-flag",
        str(home / "result"),
        "--reason",
        REASON,
        "--result-reason",
        RESULT_REASON,
        "--log-file",
        str(home / "log" / "bridge.log"),
        "--log-level",
        str(level),
    ]


def test_the_hook_takes_its_flags_reasons_and_log_on_the_command_line(tmp_path: Path) -> None:
    assert vars(spoken_hook_options(options(tmp_path, level=logging.DEBUG))) == {
        "spoken_flag": tmp_path / "spoken",
        "result_flag": tmp_path / "result",
        "reason": REASON,
        "result_reason": RESULT_REASON,
        "log_file": tmp_path / "log" / "bridge.log",
        "log_level": logging.DEBUG,
    }


LOG: Final = ("--log-file", "/b.log", "--log-level", "20")
RESULT: Final = ("--result-reason", RESULT_REASON)
REQUIRED_BUT_REASON: Final = (*RESULT, *LOG)


def test_the_hook_needs_the_reason_it_gives() -> None:
    with pytest.raises(SystemExit):
        _ = spoken_hook_options(["--spoken-flag", "/s", "--result-flag", "/r", *REQUIRED_BUT_REASON])


def test_the_hook_needs_the_reason_it_gives_for_a_result() -> None:
    with pytest.raises(SystemExit):
        _ = spoken_hook_options(["--spoken-flag", "/s", "--result-flag", "/r", "--reason", REASON, *LOG])


def test_the_hook_needs_the_level_of_the_bridges_log() -> None:
    with pytest.raises(SystemExit):
        _ = spoken_hook_options(
            ["--spoken-flag", "/s", "--result-flag", "/r", "--reason", REASON, *RESULT, "--log-file", "/b.log"]
        )


def test_the_hook_logs_the_event_it_reads_at_debug_level(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="aican_assistant_claude_code.spoken_hook")
    main(options(tmp_path, level=logging.DEBUG), event=io.StringIO(stop("")))
    assert caplog.record_tuples == [
        ("aican_assistant_claude_code.spoken_hook", logging.DEBUG, f"the spoken hook read {stop('')}")
    ]


def test_the_hook_logs_its_answer_at_debug_level(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="aican_assistant_claude_code.spoken_hook")
    main(options(tmp_path, level=logging.DEBUG), event=io.StringIO(stop("All tests pass.")))
    assert caplog.messages[-1] == f"the spoken hook answered {json.dumps(BLOCK)}"


def test_the_hook_blocks_an_unsaid_turn_with_the_reason_it_was_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(options(tmp_path), event=io.StringIO(stop("All tests pass.")))
    assert json.loads(capsys.readouterr().out) == BLOCK


def test_the_hook_prints_nothing_when_the_turn_may_end(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(options(tmp_path), event=io.StringIO(stop("")))
    assert capsys.readouterr().out == ""


def test_the_hook_logs_an_event_it_cannot_read_and_fails(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(ValueError, match="Expecting value"):
        main(options(tmp_path), event=io.StringIO("not json"))
    assert caplog.messages == ["the spoken hook failed"]


async def heavy_modules_loaded_by(module: str) -> str:
    probe = f"import sys, {module}; print(sorted({{'pydantic', 'platformdirs'}} & sys.modules.keys()))"
    return (await anyio.run_process([sys.executable, "-c", probe], check=True)).stdout.decode().strip()


@pytest.mark.anyio
async def test_the_hook_starts_without_pydantic_or_platformdirs() -> None:
    assert await heavy_modules_loaded_by("aican_assistant_claude_code.spoken_hook") == "[]"


def test_the_hook_needs_the_spoken_flag(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        _ = spoken_hook_options(options(tmp_path)[2:])


def test_the_hook_needs_the_result_flag(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        _ = spoken_hook_options([*options(tmp_path)[:2], *options(tmp_path)[4:]])


def test_an_event_that_is_not_an_object_is_left_alone(tmp_path: Path) -> None:
    assert answer_to(tmp_path / "spoken", "[]") == [None]


def test_fields_of_another_type_are_taken_as_missing(tmp_path: Path) -> None:
    event = json.dumps({"hook_event_name": "Stop", "stop_hook_active": "yes", "last_assistant_message": 42})
    assert answer_to(tmp_path / "spoken", event) == [None]
