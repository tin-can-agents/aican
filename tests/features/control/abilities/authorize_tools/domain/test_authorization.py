from dataclasses import replace

from aican.features.control.abilities.authorize_tools.domain.authorization import (
    acceptance,
    declaration_of,
    refusal,
    signature,
    state_of,
    step_for,
    stored_declaration,
    waiting,
)
from aican.features.control.domain.tool import Tool


def tool(alias: str, command: str | None, declared: dict[str, object]) -> Tool:
    return Tool(
        alias=alias, command=command, declared=declared, ways=(), drawing=None, server=None, served=False, variables=()
    )


CHRONO = tool("chrono", None, {"mcp": {"command": "chrono", "args": ["serve"]}})


def test_the_parameters_of_a_command_do_not_depend_on_the_order_of_their_keys() -> None:
    assert signature("start", {"type": "object", "properties": {}}) == signature(
        "start", {"properties": {}, "type": "object"}
    )


def test_the_parameters_of_a_command_are_kept_as_json() -> None:
    assert signature("start", {"type": "object"}).parameters == '{"type": "object"}'


def test_a_declaration_is_kept_as_json_with_the_keys_it_sets() -> None:
    assert declaration_of(CHRONO) == '{"alias": "chrono", "mcp": {"args": ["serve"], "command": "chrono"}}'


def test_a_declaration_keeps_its_descriptions_and_its_desktop_entry() -> None:
    vlc = tool(
        "VLC", None, {"dbus": "org.mpris.vlc", "dbus_path": "/", "desktop": "vlc", "dbus_description": ["/spec.xml"]}
    )
    assert declaration_of(vlc) == (
        '{"alias": "VLC", "dbus": "org.mpris.vlc", "dbus_description": ["/spec.xml"], "dbus_path": "/", '
        '"desktop": "vlc"}'
    )


def test_a_declaration_keeps_its_command() -> None:
    assert declaration_of(tool("gh", "gh", {})) == '{"alias": "gh", "command": "gh"}'


def test_a_declaration_keeps_its_launch_command() -> None:
    vlc = tool("VLC", None, {"dbus": "org.mpris.vlc", "launch": ["cvlc", "--control", "dbus"]})
    assert declaration_of(vlc) == '{"alias": "VLC", "dbus": "org.mpris.vlc", "launch": ["cvlc", "--control", "dbus"]}'


def test_a_declaration_kept_without_a_launch_command_is_the_same_declaration() -> None:
    assert stored_declaration({"alias": "chrono", "launch": [], "mcp": {"args": ["serve"], "command": "chrono"}}) == (
        declaration_of(CHRONO)
    )


def test_a_declaration_kept_with_its_unset_keys_is_the_same_declaration() -> None:
    assert stored_declaration(
        {"alias": "chrono", "command": None, "dbus_description": [], "mcp": {"args": ["serve"], "command": "chrono"}}
    ) == declaration_of(CHRONO)


def test_a_refusal_attests_no_program_and_no_command() -> None:
    assert (refusal(CHRONO).program, refusal(CHRONO).commands) == (None, ())


def test_an_acceptance_attests_the_program_and_the_commands_accepted() -> None:
    start = signature("start", {})
    assert (acceptance(CHRONO, "sha256:1", (start,)).program, acceptance(CHRONO, "sha256:1", (start,)).commands) == (
        "sha256:1",
        (start,),
    )


def test_a_refused_tool_declared_another_way_stays_refused() -> None:
    assert (
        step_for(
            tool("chrono", "chrono", {}),
            refusal(CHRONO),
            None,
        )
        == "refused"
    )


def test_an_accepted_tool_whose_program_is_no_longer_found_is_checked_again() -> None:
    assert step_for(CHRONO, acceptance(CHRONO, "sha256:1", ()), None) == "recheck"


def test_a_tool_accepted_as_declared_is_allowed() -> None:
    assert state_of(CHRONO, acceptance(CHRONO, None, ())) == "allowed"


def test_a_refused_tool_stays_refused_whatever_its_declaration() -> None:
    assert state_of(replace(CHRONO, command="chrono"), refusal(CHRONO)) == "refused"


def test_a_tool_never_chosen_is_pending() -> None:
    assert state_of(CHRONO, None) == "pending"


def test_a_tool_accepted_as_declared_another_way_is_pending() -> None:
    assert state_of(replace(CHRONO, command="chrono"), acceptance(CHRONO, None, ())) == "pending"


def test_the_tools_neither_accepted_nor_refused_wait() -> None:
    radio, lamp = replace(CHRONO, alias="radio"), replace(CHRONO, alias="lamp")
    choices = {CHRONO.alias: acceptance(CHRONO, None, ()), "radio": refusal(radio)}
    assert waiting((CHRONO, radio, lamp), choices) == (lamp,)
