from typing import Final

import pytest
from aican_tool_call.ports import Presence
from aican_tool_call_dbus.domain.actions import Method, MethodCall
from aican_tool_call_dbus.domain.instances import instances_of, name_of, opening, presence_of

NAME: Final = "org.mpris.MediaPlayer2.vlc"
FIP: Final = "https://radio.example/fip"
SONG: Final = "file:///home/me/song.ogg"
OPEN_URI: Final[dict[str, object]] = {
    "kind": "dbus-method",
    "destination": NAME,
    "path": "/org/mpris/MediaPlayer2",
    "interface": "org.mpris.MediaPlayer2.Player",
    "member": "OpenUri",
    "signature": "s",
    "returns": "",
}
OPEN: Final[dict[str, object]] = {
    **OPEN_URI,
    "path": "/org/mpris/MediaPlayer2/vlc",
    "interface": "org.freedesktop.Application",
    "member": "Open",
    "signature": "asa{sv}",
}
PLAY: Final = {**OPEN_URI, "member": "Play", "signature": ""}
LAUNCH: Final[dict[str, object]] = {"kind": "program-launch", "argv": ["cvlc", "--control", "dbus"]}


def method(action: dict[str, object]) -> Method:
    fields = {key: str(value) for key, value in action.items() if key != "kind"}
    return Method(**fields)


def test_the_name_of_an_application_is_the_one_its_calls_reach() -> None:
    assert name_of((LAUNCH, OPEN_URI)) == NAME


def test_an_application_no_call_reaches_has_no_name() -> None:
    assert name_of((LAUNCH,)) is None


def test_one_target_is_opened_by_open_uri() -> None:
    assert opening((LAUNCH, OPEN_URI), (FIP,)) == MethodCall(method=method(OPEN_URI), values=(FIP,))


def test_targets_are_opened_by_the_application_interface_with_no_platform_data() -> None:
    assert opening((OPEN,), (FIP, SONG)) == MethodCall(method=method(OPEN), values=([FIP, SONG], {}))


def test_one_target_is_opened_by_the_application_interface_without_open_uri() -> None:
    assert opening((OPEN,), (FIP,)) == MethodCall(method=method(OPEN), values=([FIP], {}))


def test_open_uri_is_chosen_for_one_target_when_both_interfaces_are_accepted() -> None:
    assert opening((OPEN, OPEN_URI), (FIP,)) == MethodCall(method=method(OPEN_URI), values=(FIP,))


def test_open_uri_alone_opens_no_more_than_one_target() -> None:
    assert opening((OPEN_URI,), (FIP, SONG)) is None


@pytest.mark.parametrize(
    "other",
    [
        {"destination": "org.mpris.MediaPlayer2.mpv"},
        {"interface": "org.example.Player"},
        {"member": "Open"},
        {"signature": "as"},
        {"returns": "b"},
    ],
)
def test_a_method_that_is_not_the_standard_opens_nothing(other: dict[str, object]) -> None:
    assert opening((PLAY, {**OPEN_URI, **other}), (FIP,)) is None


def test_the_first_accepted_opening_command_is_used() -> None:
    assert opening((OPEN_URI, {**OPEN_URI, "path": "/other"}), (FIP,)) == MethodCall(
        method=method(OPEN_URI), values=(FIP,)
    )


def test_an_instance_name_of_the_tool_may_be_a_stray() -> None:
    names = (":1.4", NAME, f"{NAME}.instance2047177", "org.freedesktop.Notifications")
    assert instances_of(NAME, names) == (f"{NAME}.instance2047177",)


def test_instance_names_are_sorted() -> None:
    names = (f"{NAME}.instance9", f"{NAME}.instance10")
    assert instances_of(NAME, names) == (f"{NAME}.instance10", f"{NAME}.instance9")


def test_a_longer_name_is_not_an_instance_name() -> None:
    assert instances_of(NAME, (f"{NAME}2", f"{NAME}.other")) == ()


STRAY: Final = f"{NAME}.instance2047177"


def test_an_instance_name_held_by_another_owner_is_a_stray() -> None:
    assert presence_of(NAME, ((STRAY, ":1.9"),), owner=":1.4") == Presence(name=NAME, running=True, strays=(STRAY,))


def test_an_instance_name_held_by_the_owner_of_the_name_is_no_stray() -> None:
    assert presence_of(NAME, ((STRAY, ":1.4"),), owner=":1.4") == Presence(name=NAME, running=True, strays=())


def test_an_instance_name_of_a_tool_whose_name_is_free_is_a_stray() -> None:
    assert presence_of(NAME, ((STRAY, ":1.9"),), owner=None) == Presence(name=NAME, running=False, strays=(STRAY,))
