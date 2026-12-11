import secrets
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

import pytest
from aican_testing.session_bus import running_bus
from aican_tool_description.commands import NO_HINTS, NO_PARAMETERS, Command, Listed, Listing, Unlisted
from aican_tool_description.tools import Unreadable
from aican_tool_description_dbus.domain.application import Application, DesktopFile
from aican_tool_description_dbus.implementation.dbus.engine import Description, Introspection
from dbus_fast import Message, MessageType
from dbus_fast.aio import MessageBus

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bus(tmp_path: Path) -> AsyncIterator[str]:
    async with running_bus(tmp_path) as (address, _):
        yield address


VLC: Final = "org.mpris.MediaPlayer2.vlc"
PATH: Final = "/org/mpris/MediaPlayer2"
ROOT_SPEC: Final = "https://gitlab.example.org/spec/org.mpris.MediaPlayer2.xml"
PLAYER_SPEC: Final = "/home/me/spec/org.mpris.MediaPlayer2.Player.xml"
ENTRY: Final = "/usr/share/applications/vlc.desktop"
TP: Final = 'xmlns:tp="http://telepathy.freedesktop.org/wiki/DbusSpec#extensions-v0"'
ROOT: Final = f"""<?xml version="1.0" ?>
<node name="/Media_Player" {TP}>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise" tp:name-for-bindings="Raise">
      <tp:docstring xmlns="http://www.w3.org/1999/xhtml">
        <p>Brings the media player's user interface
          to the front.</p>
      </tp:docstring>
    </method>
    <property name="Identity" type="s" access="read">
      <tp:docstring xmlns="http://www.w3.org/1999/xhtml"><p>A <strong>friendly</strong> name.</p></tp:docstring>
    </property>
  </interface>
</node>
""".encode()
PLAYER: Final = f"""<node name="/Player_Interface" {TP}>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="Seek"><arg direction="in" type="x" name="Offset"/></method>
    <signal name="Moved"><arg name="Position" type="x"/></signal>
  </interface>
</node>
""".encode()
VLC_ENTRY: Final = b"""[Desktop Entry]
Type=Application
Name=VLC media player
Comment=Read your streams
Exec=/usr/bin/vlc --started-from-file %U
"""
LIVE: Final = Listed(
    source="dbus",
    commands=(
        Command(
            name="Live.Play",
            title="Play",
            description="",
            parameters=NO_PARAMETERS,
            hints=NO_HINTS,
            action={"kind": "dbus-method", "member": "Play"},
        ),
    ),
    note="",
)
NOT_RUNNING: Final = Unlisted(source="dbus", reason="not running")


@dataclass(frozen=True, slots=True)
class Shelf:
    descriptions: Mapping[str, bytes | Unreadable] = field(default_factory=dict[str, bytes | Unreadable])
    entries: dict[str, DesktopFile] = field(default_factory=dict[str, DesktopFile])

    async def description(self, link: str, /) -> bytes | Unreadable:
        return self.descriptions[link]

    def desktop_file(self, desktop: str, /) -> DesktopFile | None:
        return self.entries.get(desktop)


@dataclass(frozen=True, slots=True)
class Live:
    answer: Listing

    async def listing(self, _application: Application, /) -> Listing:
        return self.answer


SPECS: Final = {ROOT_SPEC: ROOT, PLAYER_SPEC: PLAYER}


APPLICATION: Final = Application(alias="VLC", name=VLC, path=None, descriptions=(), desktop=None, launch=())


def described(*links: str, desktop: str | None = None) -> Application:
    return replace(APPLICATION, path=PATH, descriptions=links, desktop=desktop)


def source(shelf: Shelf, live: Listing = LIVE) -> Description:
    return Description(documents=shelf, live=Live(live))


def entry(content: bytes = VLC_ENTRY) -> dict[str, DesktopFile]:
    return {"vlc": DesktopFile(path=ENTRY, content=content)}


def commands_of(listing: Listing) -> tuple[Command, ...]:
    return listing.commands if isinstance(listing, Listed) else ()


def names(listing: Listing) -> tuple[str, ...]:
    return tuple(command.name for command in commands_of(listing))


def reason_of(listing: Listing) -> str:
    return listing.reason if isinstance(listing, Unlisted) else ""


def note_of(listing: Listing) -> str:
    return listing.note if isinstance(listing, Listed) else ""


async def test_the_commands_come_from_every_linked_description() -> None:
    attempt = await source(Shelf(SPECS)).listing(described(ROOT_SPEC, PLAYER_SPEC))
    assert names(attempt) == (
        "org.mpris.MediaPlayer2.Raise",
        "org.mpris.MediaPlayer2.Identity.Get",
        "org.mpris.MediaPlayer2.Player.Seek",
    )


async def test_the_source_says_the_sheet_comes_from_descriptions() -> None:
    attempt = await source(Shelf(SPECS)).listing(described(ROOT_SPEC))
    assert (attempt.source, len(commands_of(attempt))) == ("dbus-description", 2)


async def test_a_described_member_is_called_on_the_declared_object() -> None:
    attempt = await source(Shelf(SPECS)).listing(described(PLAYER_SPEC))
    assert commands_of(attempt)[0].action == {
        "kind": "dbus-method",
        "destination": VLC,
        "path": PATH,
        "interface": "org.mpris.MediaPlayer2.Player",
        "member": "Seek",
        "signature": "x",
        "returns": "",
    }


async def test_a_member_is_described_by_its_docstring_as_plain_text() -> None:
    attempt = await source(Shelf(SPECS)).listing(described(ROOT_SPEC))
    assert tuple(command.description for command in commands_of(attempt)) == (
        "Brings the media player's user interface to the front.",
        "A friendly name.",
    )


async def test_an_undocumented_member_has_no_description() -> None:
    attempt = await source(Shelf(SPECS)).listing(described(PLAYER_SPEC))
    assert commands_of(attempt)[0].description == ""


async def test_a_description_that_cannot_be_read_gives_no_sheet() -> None:
    shelf = Shelf({ROOT_SPEC: Unreadable(reason=f"{ROOT_SPEC}: connection refused")})
    assert await source(shelf).listing(described(ROOT_SPEC)) == Unlisted(
        source="dbus-description", reason=f"unreadable: {ROOT_SPEC}: connection refused"
    )


@pytest.mark.parametrize("content", [b"<node><broken", b"\xff\xfe", b"<node><interface/></node>"])
async def test_a_file_that_is_no_d_bus_description_gives_no_sheet(content: bytes) -> None:
    attempt = await source(Shelf({ROOT_SPEC: content})).listing(described(ROOT_SPEC))
    assert reason_of(attempt).startswith(f"not a D-Bus description: {ROOT_SPEC}: ")


async def test_a_tool_without_a_description_is_introspected_live() -> None:
    assert await source(Shelf()).listing(APPLICATION) == LIVE


async def test_the_desktop_entry_adds_the_launch_of_the_application() -> None:
    attempt = await source(Shelf(SPECS, entry())).listing(described(PLAYER_SPEC, desktop="vlc"))
    assert commands_of(attempt)[-1].action == {"kind": "desktop-launch", "entry": ENTRY, "targets": "uris"}


async def test_the_launch_counts_among_the_commands() -> None:
    attempt = await source(Shelf(SPECS, entry())).listing(described(PLAYER_SPEC, desktop="vlc"))
    assert (attempt.source, len(commands_of(attempt))) == ("dbus-description", 2)


async def test_a_live_application_gets_its_launch_too() -> None:
    attempt = await source(Shelf(entries=entry())).listing(replace(APPLICATION, desktop="vlc"))
    assert names(attempt) == ("Live.Play", "launch")


async def test_an_application_with_no_command_gets_no_launch() -> None:
    attempt = await source(Shelf(entries=entry()), NOT_RUNNING).listing(replace(APPLICATION, desktop="vlc"))
    assert attempt == NOT_RUNNING


async def test_a_missing_desktop_entry_is_said_and_leaves_the_rest() -> None:
    attempt = await source(Shelf(SPECS)).listing(described(PLAYER_SPEC, desktop="vlc"))
    assert (names(attempt), note_of(attempt)) == (
        ("org.mpris.MediaPlayer2.Player.Seek",),
        "desktop entry vlc not found",
    )


async def test_a_desktop_entry_that_launches_nothing_is_said() -> None:
    attempt = await source(Shelf(SPECS, entry(b"[Desktop Entry]\nType=Link\n"))).listing(
        described(PLAYER_SPEC, desktop="vlc")
    )
    assert note_of(attempt) == "desktop entry vlc launches no application"


def entry_trying(program: str) -> bytes:
    return VLC_ENTRY + f"TryExec={program}\n".encode()


@pytest.mark.parametrize("program", ["/nowhere/aican-no-such-vlc", "aican-no-such-vlc"])
async def test_a_desktop_entry_whose_program_is_not_installed_is_said(program: str) -> None:
    attempt = await source(Shelf(SPECS, entry(entry_trying(program)))).listing(described(PLAYER_SPEC, desktop="vlc"))
    assert note_of(attempt) == "desktop entry vlc names a program that is not installed"


@pytest.mark.parametrize("program", [str(Path("/bin/sh").resolve()), "sh"])
async def test_a_desktop_entry_whose_program_is_installed_is_launched(program: str) -> None:
    attempt = await source(Shelf(SPECS, entry(entry_trying(program)))).listing(described(PLAYER_SPEC, desktop="vlc"))
    assert names(attempt)[-1] == "launch"


def launched(argv: tuple[str, ...]) -> Application:
    return replace(described(PLAYER_SPEC), launch=argv)


async def test_a_declared_launch_command_adds_the_launch_of_its_program() -> None:
    attempt = await source(Shelf(SPECS)).listing(launched(("sh", "-c", "true")))
    assert commands_of(attempt)[-1].action == {"kind": "program-launch", "argv": ["sh", "-c", "true"]}


async def test_a_declared_launch_command_counts_among_the_commands() -> None:
    attempt = await source(Shelf(SPECS)).listing(launched(("sh",)))
    assert (names(attempt), note_of(attempt)) == (("org.mpris.MediaPlayer2.Player.Seek", "launch"), "")


async def test_a_declared_launch_command_whose_program_is_not_installed_is_said() -> None:
    attempt = await source(Shelf(SPECS)).listing(launched(("aican-no-such-player", "--play")))
    assert (names(attempt), note_of(attempt)) == (
        ("org.mpris.MediaPlayer2.Player.Seek",),
        "the launch command names a program that is not installed: aican-no-such-player",
    )


async def test_an_application_with_no_command_gets_no_declared_launch() -> None:
    attempt = await source(Shelf(), NOT_RUNNING).listing(replace(APPLICATION, launch=("sh",)))
    assert attempt == NOT_RUNNING


PATIENCE: Final = 10.0
HEADER: Final = (
    '<!DOCTYPE node PUBLIC "-//freedesktop//DTD D-BUS Object Introspection 1.0//EN" '
    '"http://www.freedesktop.org/standards/dbus/1.0/introspect.dtd">'
)
STANDARD: Final = (
    '<interface name="org.freedesktop.DBus.Introspectable">'
    '<method name="Introspect"><arg name="data" direction="out" type="s"/></method>'
    "</interface>"
)
MPRIS: Final = (
    f"{HEADER}<node>{STANDARD}"
    '<interface name="org.mpris.MediaPlayer2.Player">'
    '<method name="PlayPause"/>'
    '<method name="Seek"><arg name="Offset" direction="in" type="x"/></method>'
    '<property name="Volume" type="d" access="readwrite"/>'
    "</interface>"
    '<interface name="org.mpris.MediaPlayer2.TrackList">'
    '<method name="GetTracksMetadata"><arg name="TrackIds" direction="in" type="ao"/>'
    '<arg name="Metadata" direction="out" type="aa{sv}"/></method>'
    "</interface></node>"
)
RECORDED: Final = {
    "/": f"{HEADER}<node>{STANDARD}<node name='org'/></node>",
    "/org": f"{HEADER}<node><node name='mpris'/></node>",
    "/org/mpris": f"{HEADER}<node><node name='MediaPlayer2'/></node>",
    "/org/mpris/MediaPlayer2": MPRIS,
}


def answering(recorded: Mapping[str, str]) -> Callable[[Message], Message | bool | None]:
    def handler(message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL or message.member != "Introspect":
            return None
        path = message.path or ""
        if path not in recorded:
            return Message.new_error(message, "org.freedesktop.DBus.Error.UnknownObject", "no such object")
        return Message.new_method_return(message, "s", [recorded[path]])

    return handler


async def served(address: str, name: str, recorded: Mapping[str, str]) -> MessageBus:
    service = await MessageBus(bus_address=address).connect()
    service.add_message_handler(answering(recorded))
    _ = await service.request_name(name)
    return service


def live(address: str, *, largest: int = 64) -> Introspection:
    return Introspection(timeout=PATIENCE, largest=largest, address=address)


async def test_a_player_on_the_bus_lists_its_methods_and_properties(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await live(bus).listing(APPLICATION)
    service.disconnect()
    assert tuple(command.name for command in commands_of(attempt)) == (
        "org.mpris.MediaPlayer2.Player.PlayPause",
        "org.mpris.MediaPlayer2.Player.Seek",
        "org.mpris.MediaPlayer2.Player.Volume.Get",
        "org.mpris.MediaPlayer2.Player.Volume.Set",
        "org.mpris.MediaPlayer2.TrackList.GetTracksMetadata",
    )


async def test_a_method_is_called_on_the_object_that_holds_it(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await live(bus).listing(APPLICATION)
    service.disconnect()
    assert commands_of(attempt)[1].action == {
        "kind": "dbus-method",
        "destination": VLC,
        "path": "/org/mpris/MediaPlayer2",
        "interface": "org.mpris.MediaPlayer2.Player",
        "member": "Seek",
        "signature": "x",
        "returns": "",
    }


async def test_a_method_returns_what_its_output_arguments_say(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await live(bus).listing(APPLICATION)
    service.disconnect()
    assert commands_of(attempt)[-1].action == {
        "kind": "dbus-method",
        "destination": VLC,
        "path": "/org/mpris/MediaPlayer2",
        "interface": "org.mpris.MediaPlayer2.TrackList",
        "member": "GetTracksMetadata",
        "signature": "ao",
        "returns": "aa{sv}",
    }


async def test_the_walk_stops_at_its_largest_number_of_objects(bus: str) -> None:
    service = await served(bus, VLC, RECORDED)
    attempt = await live(bus, largest=3).listing(APPLICATION)
    service.disconnect()
    assert attempt == Listed(source="dbus", commands=(), note="")


async def test_a_name_nobody_owns_is_not_running_and_never_started(bus: str) -> None:
    assert await live(bus).listing(APPLICATION) == Unlisted(source="dbus", reason="not running")


async def test_an_application_refusing_introspection_says_why(bus: str) -> None:
    service = await served(bus, VLC, {})
    attempt = await live(bus).listing(APPLICATION)
    service.disconnect()
    assert attempt == Unlisted(source="dbus", reason="refused: org.freedesktop.DBus.Error.UnknownObject")


async def test_unreadable_introspection_fails(bus: str) -> None:
    service = await served(bus, VLC, {"/": "<node><broken"})
    attempt = await live(bus).listing(APPLICATION)
    service.disconnect()
    assert reason_of(attempt).startswith("bus unreachable or unreadable: ")


async def test_an_unreachable_bus_fails() -> None:
    address = f"unix:abstract=aican-test-absent-{secrets.token_hex(8)}"
    attempt = await live(address).listing(APPLICATION)
    assert reason_of(attempt).startswith("bus unreachable or unreadable: ")


def unanswered(message: Message) -> bool:
    return message.member == "Introspect"


async def test_an_application_that_never_answers_fails_in_time(bus: str) -> None:
    service = await MessageBus(bus_address=bus).connect()
    service.add_message_handler(unanswered)
    _ = await service.request_name(VLC)
    attempt = await Introspection(timeout=0.02, largest=64, address=bus).listing(APPLICATION)
    service.disconnect()
    assert attempt == Unlisted(source="dbus", reason="no answer in time")
