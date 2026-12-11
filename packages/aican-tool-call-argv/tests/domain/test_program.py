from typing import Final

import pytest
from aican_tool_call.ports import Call, Done, Failed
from aican_tool_call_argv.domain.program import argv_of, outcome_of, program_of

ACTION: Final[dict[str, object]] = {"kind": "argv", "argv": ["/usr/bin/gh", "pr", "list"]}


def call(action: dict[str, object], arguments: dict[str, object]) -> Call:
    return Call(action=action, parameters={}, arguments=arguments, instance=None)


def test_a_command_line_is_run_word_for_word() -> None:
    assert argv_of(ACTION) == ("/usr/bin/gh", "pr", "list")


@pytest.mark.parametrize(
    "action",
    [
        {},
        {**ACTION, "kind": "program-launch"},
        {"kind": "argv"},
        {"kind": "argv", "argv": "/usr/bin/gh"},
        {"kind": "argv", "argv": []},
        {"kind": "argv", "argv": ["gh", "pr"]},
        {"kind": "argv", "argv": ["/usr/bin/gh", 1]},
        {"kind": "argv", "argv": ["/usr/bin/gh", "p\0r"]},
    ],
)
def test_anything_else_is_no_command_line(action: dict[str, object]) -> None:
    assert argv_of(action) is None


def test_a_call_runs_its_command_line() -> None:
    assert program_of(call(ACTION, {})) == ("/usr/bin/gh", "pr", "list")


def test_a_call_of_another_kind_runs_nothing() -> None:
    assert program_of(call({"kind": "mcp-tool"}, {})) == Failed(reason="this command is not a program to run")


def test_a_command_line_takes_no_argument() -> None:
    assert program_of(call(ACTION, {"web": True, "all": True})) == Failed(reason="not taken: all, web")


def test_a_program_that_ends_well_is_done() -> None:
    assert outcome_of("/bin/a", 0, "a warning") == Done(value=None)


def test_a_program_that_fails_gives_the_last_line_it_wrote() -> None:
    assert outcome_of("/bin/a", 2, "Trying\n  no such thing \n\n") == Failed(
        reason="/bin/a ended with code 2: no such thing"
    )


def test_a_program_that_fails_without_a_word_gives_its_code() -> None:
    assert outcome_of("/bin/a", 1, " \n") == Failed(reason="/bin/a ended with code 1")


def test_a_long_line_is_cut_short() -> None:
    assert outcome_of("/bin/a", 1, "x" * 300) == Failed(reason=f"/bin/a ended with code 1: {'x' * 200}")
