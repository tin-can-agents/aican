from typing import Final

import pytest
from aican_tool_watch.tools import Tool
from aican_tool_watch_dbus.domain.watch import (
    ACTIVITIES,
    Followed,
    ReadStatus,
    Watched,
    gone,
    owned,
    plays,
    reads_of,
    signalled,
    told,
    tool_named,
    untold,
    watched_of,
    watched_tools,
)

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
ROOT: Final = "org.mpris.MediaPlayer2"
DESTINATION: Final = "org.mpris.MediaPlayer2.player"
PATH: Final = "/org/mpris/MediaPlayer2"
(ACTIVITY,) = ACTIVITIES
WATCHED: Final = Watched(alias="Player", destination=DESTINATION, path=PATH, activity=ACTIVITY)
QUIET: Final = Watched(alias="Quiet", destination="org.example.quiet", path="/", activity=None)
TOOLS: Final = (WATCHED, QUIET)


def method(interface: str, path: str = PATH) -> dict[str, object]:
    return {"kind": "dbus-method", "destination": DESTINATION, "path": path, "interface": interface, "member": "Do"}


def tool(*actions: dict[str, object]) -> Tool:
    return Tool(alias="Player", actions=actions)


def test_a_tool_is_watched_from_its_accepted_actions() -> None:
    assert watched_of(tool(method(ROOT), method(PLAYER))) == WATCHED


def test_a_tool_is_watched_where_its_activity_lives() -> None:
    assert watched_of(tool(method(ROOT, "/elsewhere"), method(PLAYER))) == WATCHED


def test_a_tool_without_the_interface_of_an_activity_is_watched_for_its_presence() -> None:
    assert watched_of(tool(method("org.example", "/app"), method("org.example", "/b"))) == Watched(
        alias="Player", destination=DESTINATION, path="/app", activity=None
    )


def test_a_property_tells_the_interface_of_an_activity_too() -> None:
    assert watched_of(tool({**method(PLAYER), "kind": "dbus-property"})) == WATCHED


@pytest.mark.parametrize(
    "action",
    [
        {},
        {"kind": "desktop-launch", "entry": "app.desktop"},
        {**method(PLAYER), "kind": "other"},
        {**method(PLAYER), "destination": None},
        {**method(PLAYER), "path": 1},
        {**method(PLAYER), "interface": ["a"]},
    ],
)
def test_a_tool_without_a_call_on_the_bus_is_not_watched(action: dict[str, object]) -> None:
    assert watched_of(tool(action)) is None


def test_only_the_tools_with_a_call_on_the_bus_are_watched() -> None:
    assert watched_tools((tool(), tool(method(PLAYER)))) == (WATCHED,)


@pytest.mark.parametrize("name", [DESTINATION, f"{DESTINATION}.instance4242"])
def test_the_name_of_a_tool_and_those_below_it_are_the_tool(name: str) -> None:
    assert tool_named(TOOLS, name) == WATCHED


@pytest.mark.parametrize("name", [f"{DESTINATION}s", "org.example.else"])
def test_any_other_name_is_no_tool(name: str) -> None:
    assert tool_named(TOOLS, name) is None


def followed(tool: Watched, name: str, owner: str, *, told: bool = False) -> Followed:
    return Followed(tool=tool, name=name, owner=owner, told=told)


ONE: Final = followed(WATCHED, DESTINATION, ":1.1")
INSTANCE: Final = followed(WATCHED, f"{DESTINATION}.instance2", ":1.1")
SILENT: Final = followed(QUIET, QUIET.destination, ":1.1")


def test_a_name_that_gets_an_owner_is_followed() -> None:
    assert owned((), WATCHED, DESTINATION, ":1.1") == (ONE,)


def test_a_name_that_changes_owner_is_followed_once_and_its_status_unknown() -> None:
    before = (followed(WATCHED, DESTINATION, ":1.9", told=True), SILENT)
    assert owned(before, WATCHED, DESTINATION, ":1.1") == (SILENT, ONE)


def test_a_name_without_an_owner_is_no_longer_followed() -> None:
    assert gone((ONE, SILENT), DESTINATION) == (SILENT,)


def test_a_tool_that_appears_has_its_status_read() -> None:
    assert reads_of(WATCHED, DESTINATION, fresh=True) == (
        ReadStatus(name=DESTINATION, path=PATH, activity=ACTIVITY, fresh=True),
    )


def test_a_tool_without_an_activity_has_nothing_read() -> None:
    assert reads_of(QUIET, QUIET.destination, fresh=True) == ()


def test_a_name_whose_status_is_unknown_is_found() -> None:
    assert untold((SILENT, ONE), DESTINATION) == ONE


def test_a_name_whose_status_was_told_is_not() -> None:
    assert untold((followed(WATCHED, DESTINATION, ":1.1", told=True),), DESTINATION) is None


def test_a_signal_concerns_every_name_of_its_owner() -> None:
    assert signalled((ONE, INSTANCE), ":1.1", PATH, PLAYER) == (ONE, INSTANCE)


@pytest.mark.parametrize(
    ("owner", "path", "interface"),
    [(":1.7", PATH, PLAYER), (":1.1", "/else", PLAYER), (":1.1", PATH, ROOT)],
)
def test_a_signal_of_another_owner_path_or_interface_concerns_no_name(owner: str, path: str, interface: str) -> None:
    assert signalled((ONE,), owner, path, interface) == ()


def test_a_signal_concerns_no_tool_without_an_activity() -> None:
    assert signalled((SILENT,), ":1.1", "/", PLAYER) == ()


def test_only_the_names_told_are_marked() -> None:
    assert told((ONE, INSTANCE), frozenset({DESTINATION})) == (
        followed(WATCHED, DESTINATION, ":1.1", told=True),
        INSTANCE,
    )


def test_a_tool_plays_when_its_activity_says_so() -> None:
    assert [plays(ONE, status) for status in ("Playing", "Paused")] == [True, False]


def test_a_tool_without_an_activity_never_plays() -> None:
    assert not plays(SILENT, "Playing")
