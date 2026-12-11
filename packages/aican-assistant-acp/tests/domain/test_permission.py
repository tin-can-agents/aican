from dataclasses import replace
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
    foreground_notice,
    granted,
    permitted,
    refusal,
    refused_name,
    speaks,
)

PREFIX: Final = "mcp__tool-notes__"
OWN: Final = "mcp__voice__"
LIMIT: Final = 3.0
SPEAKING: Final = frozenset({"reply", "end_session"})
ACCEPTED: Final = Accepted(
    prefixes=(PREFIX,),
    commands=frozenset({"ls"}),
    own=OWN,
    after_a_stop=frozenset({"reply"}),
    speaking=SPEAKING,
    foreground_limit=LIMIT,
)
UNLIMITED: Final = Accepted(
    prefixes=(PREFIX,),
    commands=frozenset({"ls"}),
    own=OWN,
    after_a_stop=frozenset({"reply"}),
    speaking=SPEAKING,
    foreground_limit=0.0,
)
OFFERED: Final = (
    Option(option_id="always", kind="allow_always"),
    Option(option_id="once", kind="allow_once"),
    Option(option_id="no", kind="reject_once"),
    Option(option_id="never", kind="reject_always"),
)


def command(text: str | None, *, options: tuple[Option, ...] = OFFERED, timeout: float | None = 1.0) -> Request:
    return Request(
        title=f"`{text}`", kind="execute", command=text, options=options, main=True, background=False, timeout=timeout
    )


def run(*, main: bool, background: bool, timeout: float | None) -> Request:
    return Request(
        title="`ls`", kind="execute", command="ls", options=OFFERED, main=main, background=background, timeout=timeout
    )


def tool(title: str, *, kind: str | None = "other") -> Request:
    return Request(title=title, kind=kind, command=None, options=OFFERED, main=True, background=False, timeout=None)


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
    assert refused_name(replace(command("  ", options=()), title="Terminal")) == "Terminal"


def test_a_granted_request_is_allowed_once() -> None:
    assert answer(command("ls"), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="once"), refused=None, blocking=False
    )


def test_a_granted_request_offered_only_to_allow_always_is_allowed_always() -> None:
    always = (Option(option_id="always", kind="allow_always"),)
    assert answer(command("ls", options=always), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="always"), refused=None, blocking=False
    )


def test_a_granted_request_that_offers_no_way_to_allow_is_refused() -> None:
    offered = (Option(option_id="no", kind="reject_once"),)
    assert answer(command("ls", options=offered), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="no"), refused="ls", blocking=False
    )


def test_a_refused_request_is_rejected_once_and_named() -> None:
    assert answer(command("rm -r notes"), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="no"), refused="rm", blocking=False
    )


def test_a_refused_request_offered_only_to_reject_always_is_rejected_always() -> None:
    never = (Option(option_id="never", kind="reject_always"),)
    assert answer(command("rm", options=never), ACCEPTED, stopped=False, unannounced=False).outcome == Selected(
        option_id="never"
    )


def test_a_refused_request_that_offers_no_way_to_reject_is_cancelled() -> None:
    assert answer(command("rm", options=()), ACCEPTED, stopped=False, unannounced=False).outcome == Cancelled()


def test_after_a_stop_even_an_accepted_request_is_rejected_without_a_word() -> None:
    assert answer(command("ls"), ACCEPTED, stopped=True, unannounced=False) == Answer(
        outcome=Selected(option_id="no"), refused=None, blocking=False
    )


def test_after_a_stop_a_tool_of_an_accepted_server_is_still_allowed() -> None:
    assert answer(tool(f"{PREFIX}search"), ACCEPTED, stopped=True, unannounced=False) == Answer(
        outcome=Selected(option_id="once"), refused=None, blocking=False
    )


def test_after_a_stop_a_tool_of_a_server_not_accepted_is_rejected_without_a_word() -> None:
    assert answer(tool("mcp__tool-mail__send"), ACCEPTED, stopped=True, unannounced=False) == Answer(
        outcome=Selected(option_id="no"), refused=None, blocking=False
    )


def test_after_a_stop_a_command_titled_like_a_tool_of_an_accepted_server_is_rejected() -> None:
    assert not permitted(replace(command("ls"), title=f"{PREFIX}search"), ACCEPTED, stopped=True, unannounced=False)


def test_the_refusal_names_the_tool_in_the_sentence() -> None:
    assert refusal("{tool} was refused.", "rm") == "rm was refused."


@pytest.mark.parametrize("name", ["reply", "end_session", "board", "play", "stop_clip"])
def test_a_tool_of_the_bridge_itself_is_allowed_in_silence(name: str) -> None:
    assert answer(tool(f"{OWN}{name}"), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="once"), refused=None, blocking=False
    )


def test_after_a_stop_the_reply_of_the_bridge_is_still_allowed() -> None:
    assert permitted(tool(f"{OWN}reply"), ACCEPTED, stopped=True, unannounced=False)


def test_after_a_stop_another_tool_of_the_bridge_is_refused() -> None:
    assert not permitted(tool(f"{OWN}play"), ACCEPTED, stopped=True, unannounced=False)


def test_a_command_titled_like_a_tool_of_the_bridge_is_not_its_tool() -> None:
    assert not permitted(replace(command("rm"), title=f"{OWN}reply"), ACCEPTED, stopped=False, unannounced=False)


def test_a_title_that_only_starts_like_a_tool_of_the_bridge_is_not_its_tool() -> None:
    assert not permitted(tool(f"{OWN}reply now"), ACCEPTED, stopped=False, unannounced=False)


def test_a_foreground_command_of_the_main_agent_without_a_timeout_is_rejected_without_a_word() -> None:
    assert answer(run(main=True, background=False, timeout=None), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="no"), refused=None, blocking=True
    )


def test_a_foreground_command_of_the_main_agent_that_may_last_longer_than_the_limit_is_rejected() -> None:
    assert answer(run(main=True, background=False, timeout=3.5), ACCEPTED, stopped=False, unannounced=False).blocking


@pytest.mark.parametrize("timeout", [0.5, LIMIT])
def test_a_foreground_command_of_the_main_agent_within_the_limit_is_granted(timeout: float) -> None:
    assert answer(
        run(main=True, background=False, timeout=timeout), ACCEPTED, stopped=False, unannounced=False
    ) == Answer(outcome=Selected(option_id="once"), refused=None, blocking=False)


def test_a_command_of_the_main_agent_in_the_background_is_granted_whatever_its_timeout() -> None:
    assert not answer(
        run(main=True, background=True, timeout=None), ACCEPTED, stopped=False, unannounced=False
    ).blocking


def test_a_command_of_a_subagent_in_the_foreground_is_granted_whatever_its_timeout() -> None:
    assert not answer(
        run(main=False, background=False, timeout=None), ACCEPTED, stopped=False, unannounced=False
    ).blocking


def test_no_limit_grants_a_foreground_command_without_a_timeout() -> None:
    assert not answer(
        run(main=True, background=False, timeout=None), UNLIMITED, stopped=False, unannounced=False
    ).blocking


def test_a_command_that_is_not_accepted_is_refused_aloud_rather_than_handed_out() -> None:
    assert answer(command("rm", timeout=None), ACCEPTED, stopped=False, unannounced=False) == Answer(
        outcome=Selected(option_id="no"), refused="rm", blocking=False
    )


def test_after_a_stop_a_foreground_command_is_rejected_without_being_handed_out() -> None:
    assert not answer(
        run(main=True, background=False, timeout=None), ACCEPTED, stopped=True, unannounced=False
    ).blocking


def test_a_tool_of_an_accepted_server_is_granted_without_a_timeout() -> None:
    assert not answer(tool(f"{PREFIX}search"), ACCEPTED, stopped=False, unannounced=False).blocking


def test_the_reply_of_the_bridge_is_allowed_without_a_timeout() -> None:
    assert not answer(tool(f"{OWN}reply"), ACCEPTED, stopped=False, unannounced=False).blocking


def test_the_notice_of_a_foreground_command_names_the_limit_in_seconds() -> None:
    assert foreground_notice("At most {seconds} s.", 3.0) == "At most 3 s."


def test_the_notice_of_a_foreground_command_keeps_a_fraction_of_a_second() -> None:
    assert foreground_notice("At most {seconds} s.", 2.5) == "At most 2.5 s."


def test_after_a_stop_a_tool_of_an_accepted_server_that_offers_no_way_to_allow_is_rejected_without_a_word() -> None:
    offered = (Option(option_id="no", kind="reject_once"),)
    assert (
        answer(replace(tool(f"{PREFIX}search"), options=offered), ACCEPTED, stopped=True, unannounced=False).refused
        is None
    )


def test_a_limit_below_a_second_still_limits_a_foreground_command() -> None:
    assert answer(
        run(main=True, background=False, timeout=None),
        replace(ACCEPTED, foreground_limit=0.5),
        stopped=False,
        unannounced=False,
    ).blocking


@pytest.mark.parametrize("request_made", [command("ls"), tool(f"{PREFIX}search"), tool(f"{OWN}board")])
def test_before_the_assistant_speaks_every_tool_is_rejected_without_a_word(request_made: Request) -> None:
    assert answer(request_made, ACCEPTED, stopped=False, unannounced=True) == Answer(
        outcome=Selected(option_id="no"), refused=None, blocking=False
    )


@pytest.mark.parametrize("name", ["reply", "end_session"])
def test_before_the_assistant_speaks_the_tools_that_speak_are_allowed(name: str) -> None:
    assert permitted(tool(f"{OWN}{name}"), ACCEPTED, stopped=False, unannounced=True)


def test_before_the_assistant_speaks_after_a_stop_only_the_reply_is_allowed() -> None:
    assert not permitted(tool(f"{OWN}end_session"), ACCEPTED, stopped=True, unannounced=True)


def test_before_the_assistant_speaks_a_foreground_command_is_rejected_without_being_handed_out() -> None:
    assert not answer(
        run(main=True, background=False, timeout=None), ACCEPTED, stopped=False, unannounced=True
    ).blocking


@pytest.mark.parametrize("name", ["reply", "end_session"])
def test_a_tool_of_the_bridge_that_speaks_speaks(name: str) -> None:
    assert speaks(f"{OWN}{name}", "other", ACCEPTED)


@pytest.mark.parametrize(
    ("title", "kind"),
    [(f"{OWN}board", "other"), (f"{OWN}reply", "execute"), (f"{PREFIX}reply", "other"), ("Read notes.md", "read")],
)
def test_any_other_tool_does_not_speak(title: str, kind: str | None) -> None:
    assert not speaks(title, kind, ACCEPTED)
