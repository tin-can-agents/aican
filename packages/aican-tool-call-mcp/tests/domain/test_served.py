from dataclasses import replace
from typing import Final

import pytest
from aican_tool_call.ports import Failed
from aican_tool_call_mcp.domain.served import (
    Offered,
    Served,
    environment_of,
    failed_with,
    served_by,
    unaccepted,
    without,
)

ACTION: Final[dict[str, object]] = {"kind": "mcp-tool", "name": "start", "command": "chrono", "args": ["serve", "a b"]}
START_SERVED: Final = Served(name="start", command="chrono", args=(), environment=())
START: Final = Offered(name="start", parameters={"type": "object"})


def test_a_tool_is_served_by_the_command_of_its_server() -> None:
    assert served_by(ACTION) == Served(name="start", command="chrono", args=("serve", "a b"), environment=())


def test_a_tool_is_served_with_the_variables_its_action_names() -> None:
    assert served_by({**ACTION, "environment": ["KEY"]}) == Served(
        name="start", command="chrono", args=("serve", "a b"), environment=("KEY",)
    )


@pytest.mark.parametrize(
    "action",
    [
        {},
        {**ACTION, "kind": "argv"},
        {**ACTION, "name": 1},
        {**ACTION, "command": None},
        {**ACTION, "args": "serve"},
        {**ACTION, "args": ["serve", 1]},
        {**ACTION, "environment": "KEY"},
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


def test_a_tool_that_fails_gives_what_it_said() -> None:
    assert failed_with("start", "no\n battery\nleft") == Failed(reason="start failed: no battery left")


def test_a_tool_that_fails_without_a_word_says_so() -> None:
    assert failed_with("start", " ") == Failed(reason="start failed")


def test_a_long_failure_is_cut_short() -> None:
    assert failed_with("start", "x" * 300) == Failed(reason=f"start failed: {'x' * 200}")


def test_a_server_is_given_the_variables_its_action_names() -> None:
    assert environment_of(replace(START_SERVED, environment=("KEY",)), {"KEY": "s3", "HOME": "/"}) == {"KEY": "s3"}


def test_a_server_is_given_no_other_variable() -> None:
    assert environment_of(START_SERVED, {"KEY": "s3"}) == {}


@pytest.mark.parametrize("variables", [{}, {"KEY": ""}])
def test_a_variable_that_is_not_set_is_told_by_its_name(variables: dict[str, str]) -> None:
    assert environment_of(replace(START_SERVED, environment=("KEY", "KEY")), variables) == Failed(
        reason="not set in the environment of the bridge: KEY, KEY"
    )


def test_a_secret_is_hidden_wherever_it_is_said() -> None:
    assert without(("s3", "t4"), "s3 and t4, s3 again") == "[secret] and [secret], [secret] again"
