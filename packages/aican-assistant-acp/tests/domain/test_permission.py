from typing import Final

import pytest
from aican_assistant_acp.domain.permission import (
    Accepted,
    Answer,
    Cancelled,
    Option,
    Request,
    Selected,
    accepted_command,
    answer,
    granted,
    permitted,
    refusal,
    refused_name,
)

PREFIX: Final = "mcp__tool-notes__"
OWN: Final = "mcp__voice__"
ACCEPTED: Final = Accepted(prefixes=(PREFIX,), commands=frozenset({"ls"}), own=OWN, after_a_stop=frozenset({"reply"}))
OFFERED: Final = (
    Option(option_id="always", kind="allow_always"),
    Option(option_id="once", kind="allow_once"),
    Option(option_id="no", kind="reject_once"),
    Option(option_id="never", kind="reject_always"),
)


def command(text: str | None, *, options: tuple[Option, ...] = OFFERED) -> Request:
    return Request(title=f"`{text}`", kind="execute", command=text, options=options)


def tool(title: str, *, kind: str | None = "other") -> Request:
    return Request(title=title, kind=kind, command=None, options=OFFERED)


@pytest.mark.parametrize("text", ["ls", "ls -la notes", "  ls\tnotes"])
def test_an_accepted_command_alone_or_with_arguments_is_accepted(text: str) -> None:
    assert accepted_command(text, frozenset({"ls"}))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "lsof",
        "rm ls",
        "ls; rm -r notes",
        "ls && rm -r notes",
        "ls | sh",
        "ls $(rm -r notes)",
        "ls `rm -r notes`",
        "ls > notes",
        "ls < notes",
        "ls\nrm -r notes",
        "ls & rm -r notes",
    ],
)
def test_another_command_or_one_joined_by_a_shell_operator_is_not_accepted(text: str) -> None:
    assert not accepted_command(text, frozenset({"ls"}))


def test_a_command_to_run_is_granted_by_the_accepted_commands() -> None:
    assert granted(command("ls notes"), ACCEPTED)


def test_a_command_to_run_without_its_text_is_not_granted() -> None:
    assert not granted(command(None), ACCEPTED)


@pytest.mark.parametrize("name", ["search", "list_notes", "read-note"])
def test_a_tool_of_an_accepted_server_is_granted(name: str) -> None:
    assert granted(tool(f"{PREFIX}{name}"), ACCEPTED)


@pytest.mark.parametrize(
    "title", [PREFIX, f"{PREFIX}search notes", f"{PREFIX}search;", "mcp__tool-mail__send", "Read notes.txt"]
)
def test_a_title_that_is_not_a_tool_of_an_accepted_server_is_not_granted(title: str) -> None:
    assert not granted(tool(title), ACCEPTED)


def test_a_command_titled_like_a_tool_of_an_accepted_server_is_not_granted() -> None:
    assert not granted(tool(f"{PREFIX}search", kind="execute"), ACCEPTED)


def test_a_refused_command_is_named_by_its_program() -> None:
    assert refused_name(command("rm -r notes")) == "rm"


def test_a_refused_tool_is_named_by_its_title() -> None:
    assert refused_name(tool("mcp__tool-mail__send")) == "mcp__tool-mail__send"


def test_a_command_without_its_text_is_named_by_its_title() -> None:
    assert refused_name(Request(title="Terminal", kind="execute", command="  ", options=())) == "Terminal"


def test_a_granted_request_is_allowed_once() -> None:
    assert answer(command("ls"), ACCEPTED, stopped=False) == Answer(outcome=Selected(option_id="once"), refused=None)


def test_a_granted_request_offered_only_to_allow_always_is_allowed_always() -> None:
    always = (Option(option_id="always", kind="allow_always"),)
    assert answer(command("ls", options=always), ACCEPTED, stopped=False) == Answer(
        outcome=Selected(option_id="always"), refused=None
    )


def test_a_granted_request_that_offers_no_way_to_allow_is_refused() -> None:
    offered = (Option(option_id="no", kind="reject_once"),)
    assert answer(command("ls", options=offered), ACCEPTED, stopped=False) == Answer(
        outcome=Selected(option_id="no"), refused="ls"
    )


def test_a_refused_request_is_rejected_once_and_named() -> None:
    assert answer(command("rm -r notes"), ACCEPTED, stopped=False) == Answer(
        outcome=Selected(option_id="no"), refused="rm"
    )


def test_a_refused_request_offered_only_to_reject_always_is_rejected_always() -> None:
    never = (Option(option_id="never", kind="reject_always"),)
    assert answer(command("rm", options=never), ACCEPTED, stopped=False).outcome == Selected(option_id="never")


def test_a_refused_request_that_offers_no_way_to_reject_is_cancelled() -> None:
    assert answer(command("rm", options=()), ACCEPTED, stopped=False).outcome == Cancelled()


def test_after_a_stop_even_an_accepted_request_is_rejected_without_a_word() -> None:
    assert answer(command("ls"), ACCEPTED, stopped=True) == Answer(outcome=Selected(option_id="no"), refused=None)


def test_after_a_stop_a_tool_of_an_accepted_server_is_still_allowed() -> None:
    assert answer(tool(f"{PREFIX}search"), ACCEPTED, stopped=True) == Answer(
        outcome=Selected(option_id="once"), refused=None
    )


def test_after_a_stop_a_tool_of_a_server_not_accepted_is_rejected_without_a_word() -> None:
    assert answer(tool("mcp__tool-mail__send"), ACCEPTED, stopped=True) == Answer(
        outcome=Selected(option_id="no"), refused=None
    )


def test_after_a_stop_a_command_titled_like_a_tool_of_an_accepted_server_is_rejected() -> None:
    assert not permitted(
        Request(title=f"{PREFIX}search", kind="execute", command="ls", options=OFFERED), ACCEPTED, stopped=True
    )


def test_the_refusal_names_the_tool_in_the_sentence() -> None:
    assert refusal("{tool} was refused.", "rm") == "rm was refused."


@pytest.mark.parametrize("name", ["reply", "end_session", "board", "play", "stop_clip"])
def test_a_tool_of_the_bridge_itself_is_allowed_in_silence(name: str) -> None:
    assert answer(tool(f"{OWN}{name}"), ACCEPTED, stopped=False) == Answer(
        outcome=Selected(option_id="once"), refused=None
    )


def test_after_a_stop_the_reply_of_the_bridge_is_still_allowed() -> None:
    assert permitted(tool(f"{OWN}reply"), ACCEPTED, stopped=True)


def test_after_a_stop_another_tool_of_the_bridge_is_refused() -> None:
    assert not permitted(tool(f"{OWN}play"), ACCEPTED, stopped=True)


def test_a_command_titled_like_a_tool_of_the_bridge_is_not_its_tool() -> None:
    assert not permitted(
        Request(title=f"{OWN}reply", kind="execute", command="rm", options=OFFERED), ACCEPTED, stopped=False
    )


def test_a_title_that_only_starts_like_a_tool_of_the_bridge_is_not_its_tool() -> None:
    assert not permitted(tool(f"{OWN}reply now"), ACCEPTED, stopped=False)
