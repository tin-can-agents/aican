from dataclasses import replace
from typing import Final

import pytest
from aican_tool_call.ports import Done, Failed
from aican_tool_call_mcp.domain.served import Offered, Served, outcome_of, served_by, unaccepted

ACTION: Final[dict[str, object]] = {"kind": "mcp-tool", "name": "start", "command": "chrono", "args": ["serve", "a b"]}
START: Final = Offered(name="start", parameters={"type": "object"})


def test_a_tool_is_served_by_the_command_of_its_server() -> None:
    assert served_by(ACTION) == Served(name="start", command="chrono", args=("serve", "a b"))


@pytest.mark.parametrize(
    "action",
    [
        {},
        {**ACTION, "kind": "argv"},
        {**ACTION, "name": 1},
        {**ACTION, "command": None},
        {**ACTION, "args": "serve"},
        {**ACTION, "args": ["serve", 1]},
        {"kind": "mcp-tool", "name": "start"},
    ],
)
def test_anything_else_is_served_by_nothing(action: dict[str, object]) -> None:
    assert served_by(action) is None


def test_a_tool_offered_as_it_was_accepted_is_called() -> None:
    assert unaccepted(START, (replace(START, name="stop"), START)) is None


@pytest.mark.parametrize(
    "offered",
    [(), (replace(START, name="stop"),), (replace(START, parameters={"type": "object", "required": ["all"]}),)],
)
def test_a_tool_no_longer_offered_as_it_was_accepted_is_refused(offered: tuple[Offered, ...]) -> None:
    assert unaccepted(START, offered) == Failed(
        reason="its server no longer offers start as it was accepted: draw its sheet up again"
    )


def test_a_tool_that_answers_is_done() -> None:
    assert outcome_of("start", ("started",), failed=False) == Done(value=None)


def test_a_tool_that_fails_gives_what_it_said() -> None:
    assert outcome_of("start", ("no\n battery", "left"), failed=True) == Failed(reason="start failed: no battery left")


def test_a_tool_that_fails_without_a_word_says_so() -> None:
    assert outcome_of("start", (), failed=True) == Failed(reason="start failed")


def test_a_long_failure_is_cut_short() -> None:
    assert outcome_of("start", ("x" * 300,), failed=True) == Failed(reason=f"start failed: {'x' * 200}")
