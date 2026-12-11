import secrets
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_testing.session_bus import running_bus
from aican_tool_call.ports import Call, Done, Failed, NoOpening, Presence
from aican_tool_call_dbus.domain.actions import Method, Property
from aican_tool_call_dbus.implementation.dbus.engine import SessionBus, owners_of, uri_of
from dbus_fast import DBusError, Message, MessageType, Variant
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
PLAYER: Final = "org.mpris.MediaPlayer2.Player"
PROPERTIES: Final = "org.freedesktop.DBus.Properties"
SEEK: Final = Method(destination=VLC, path=PATH, interface=PLAYER, member="Seek", signature="x", returns="")
METADATA: Final = Method(
    destination=VLC, path=PATH, interface=PLAYER, member="GetMetadata", signature="a{sv}", returns="a{sv}"
)
QUEUE: Final = Method(destination=VLC, path=PATH, interface=PLAYER, member="Queue", signature="av", returns="")
BROKEN: Final = Method(destination=VLC, path=PATH, interface=PLAYER, member="Break", signature="", returns="")
LIAR: Final = Method(destination=VLC, path=PATH, interface=PLAYER, member="Lie", signature="", returns="s")
VOLUME: Final = Property(destination=VLC, path=PATH, interface=PLAYER, name="Volume", signature="d")
SET_VOLUME: Final = Property(destination=VLC, path=PATH, interface=PLAYER, name="Volume", signature="d")


@dataclass(slots=True)
class Player:
    received: list[tuple[str, list[object]]] = field(default_factory=list[tuple[str, list[object]]])

    def answer(self, message: Message) -> Message | None:
        if message.message_type is not MessageType.METHOD_CALL:
            return None
        body = cast("list[object]", message.body)
        self.received.append((message.member or "", body))
        replies: dict[str, Callable[[], Message]] = {
            "Queue": lambda: Message.new_method_return(message),
            "Seek": lambda: Message.new_method_return(message),
            "OpenUri": lambda: Message.new_method_return(message),
            "GetMetadata": lambda: Message.new_method_return(message, "a{sv}", body),
            "Lie": lambda: Message.new_method_return(message, "i", [1]),
            "Get": lambda: Message.new_method_return(message, "v", [Variant("d", 0.5)]),
            "Set": lambda: Message.new_method_return(message),
        }
        reply = replies.get(message.member or "")
        return Message.new_error(message, "org.example.Error.Broken", "broken") if reply is None else reply()


async def served(address: str, player: Player) -> MessageBus:
    service = await MessageBus(bus_address=address).connect()
    service.add_message_handler(player.answer)
    _ = await service.request_name(VLC)
    return service


async def test_a_method_is_called_with_its_arguments(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).called(SEEK, (5,))
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("Seek", [5])])


async def test_what_a_method_returns_comes_back_as_json(bus: str) -> None:
    service = await served(bus, Player())
    values: tuple[object, ...] = ({"xesam:title": "Song", "xesam:trackNumber": 3},)
    outcome = await SessionBus(timeout=5.0, address=bus).called(METADATA, values)
    service.disconnect()
    assert outcome == Done(value={"xesam:title": "Song", "xesam:trackNumber": 3})


async def test_a_list_of_variants_reaches_the_application(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).called(QUEUE, (["Song", 3],))
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("Queue", [[Variant("s", "Song"), Variant("x", 3)]])])


async def test_a_property_is_read(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).read(VOLUME)
    service.disconnect()
    assert outcome == Done(value=0.5)


async def test_a_property_is_set_to_its_value(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).write(SET_VOLUME, 1)
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("Set", [PLAYER, "Volume", Variant("d", 1.0)])])


async def test_an_application_not_on_the_bus_is_not_running(bus: str) -> None:
    outcome = await SessionBus(timeout=5.0, address=bus).called(SEEK, (5,))
    assert outcome == Failed(reason="the application is not running: launch it first")


async def test_an_error_of_the_application_is_said(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).called(BROKEN, ())
    service.disconnect()
    assert outcome == Failed(reason="org.example.Error.Broken: broken")


async def test_an_answer_of_another_type_than_described_is_refused(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).called(LIAR, ())
    service.disconnect()
    assert outcome == Failed(
        reason='com.dubstepdish.dbus.next.ClientError: method call returned unexpected signature: "i"'
    )


def silent(message: Message) -> bool:
    return message.member == "Get"


async def test_an_application_that_never_answers_fails_in_time(bus: str) -> None:
    service = await MessageBus(bus_address=bus).connect()
    service.add_message_handler(silent)
    _ = await service.request_name(VLC)
    outcome = await SessionBus(timeout=0.02, address=bus).read(VOLUME)
    service.disconnect()
    assert outcome == Failed(reason="no answer in time")


def reason_start(outcome: Done | Failed) -> str:
    return outcome.reason[: len("session bus unreachable: ")] if isinstance(outcome, Failed) else ""


async def test_an_unreachable_bus_says_so() -> None:
    address = f"unix:abstract=aican-test-absent-{secrets.token_hex(8)}"
    outcome = await SessionBus(timeout=5.0, address=address).read(VOLUME)
    assert reason_start(outcome) == "session bus unreachable: "


async def test_an_argument_of_the_wrong_type_is_refused_before_the_bus() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").called(SEEK, ("5",))
    assert outcome == Failed(reason="'5' cannot be passed as the D-Bus type x")


async def test_a_value_of_the_wrong_type_is_refused_before_the_bus() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").write(SET_VOLUME, "loud")
    assert outcome == Failed(reason="'loud' cannot be passed as the D-Bus type d")


def asking(signature: str) -> Method:
    return Method(destination=VLC, path=PATH, interface=PLAYER, member="Ask", signature=signature, returns="")


async def refusal(signature: str, *arguments: object) -> str:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").called(asking(signature), arguments)
    return outcome.reason if isinstance(outcome, Failed) else ""


@pytest.mark.parametrize(
    ("signature", "argument", "reason"),
    [
        ("g", "a{", "'a{' cannot be passed as the D-Bus type g"),
        ("a{ix}", {"seven": 8}, "'seven' cannot be passed as the D-Bus type i"),
        ("a{ds}", {"half": "half"}, "'half' cannot be passed as the D-Bus type d"),
    ],
)
async def test_a_text_d_bus_cannot_read_is_refused(signature: str, argument: object, reason: str) -> None:
    assert await refusal(signature, argument) == reason


@pytest.mark.parametrize(
    ("signature", "argument"), [("g", "a{sv}"), ("a{ix}", {"7": 8}), ("a{ds}", {"0.5": "half"}), ("a{sv}", {"a": 1})]
)
async def test_a_text_d_bus_can_read_goes_to_the_bus(signature: str, argument: object) -> None:
    assert (await refusal(signature, argument)).startswith("session bus unreachable: ")


async def test_a_call_with_too_few_arguments_is_refused_before_the_bus() -> None:
    assert await refusal("ss", "only one") == "zip() argument 2 is shorter than argument 1"


async def test_a_variant_beyond_what_d_bus_carries_is_refused_before_the_bus() -> None:
    assert "must be between" in await refusal("v", 2**63)


NAME: Final = VLC
BUS: Final = "org.freedesktop.DBus"
BUS_PATH: Final = "/org/freedesktop/DBus"
MONITORING: Final = "org.freedesktop.DBus.Monitoring"
OPEN_URI: Final[dict[str, object]] = {
    "kind": "dbus-method",
    "destination": VLC,
    "path": PATH,
    "interface": PLAYER,
    "member": "OpenUri",
    "signature": "s",
    "returns": "",
}
SEEKING: Final = {**OPEN_URI, "member": "Seek", "signature": "x"}
VOLUME_GET: Final[dict[str, object]] = {
    "kind": "dbus-property",
    "destination": VLC,
    "path": PATH,
    "interface": PLAYER,
    "property": "Volume",
    "signature": "d",
    "operation": "get",
}
ACTIONS: Final = (OPEN_URI,)


def asked(action: dict[str, object], required: list[str], **arguments: object) -> Call:
    return Call(action=action, parameters={"required": required}, arguments=arguments, instance=None)


async def answered(address: str, call: Call) -> tuple[object, list[tuple[str, list[object]]]]:
    player = Player()
    service = await served(address, player)
    outcome = await SessionBus(timeout=5.0, address=address).call(call)
    service.disconnect()
    return outcome, player.received


async def test_a_command_that_calls_a_method_calls_it(bus: str) -> None:
    assert await answered(bus, asked(SEEKING, ["Offset"], Offset=5)) == (Done(value=None), [("Seek", [5])])


async def test_a_command_that_reads_a_property_reads_it(bus: str) -> None:
    assert (await answered(bus, asked(VOLUME_GET, [])))[0] == Done(value=0.5)


async def test_a_command_that_sets_a_property_sets_it(bus: str) -> None:
    setting = {**VOLUME_GET, "operation": "set"}
    assert (await answered(bus, asked(setting, [], value=1)))[1] == [("Set", [PLAYER, "Volume", Variant("d", 1.0)])]


async def test_a_command_given_the_wrong_arguments_is_refused_before_the_bus() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").call(asked(SEEKING, ["Offset"]))
    assert outcome == Failed(reason="missing: Offset")


async def test_an_application_no_command_names_cannot_be_looked_for() -> None:
    assert await SessionBus(timeout=5.0, address="unix:abstract=nowhere").presence(()) == Failed(
        reason="none of its accepted commands names an application on the session bus"
    )


async def test_targets_are_opened_in_the_running_application(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).open_targets(ACTIONS, ("/home/me/a song.ogg",))
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("OpenUri", ["file:///home/me/a%20song.ogg"])])


async def test_targets_no_command_opens_are_told_so() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").open_targets((VOLUME_GET,), ("a:b",))
    assert outcome == NoOpening()


def test_a_path_becomes_a_file_uri() -> None:
    assert uri_of("/home/me/a song.ogg") == "file:///home/me/a%20song.ogg"


def test_an_address_stays_as_given() -> None:
    assert uri_of("https://radio.example/fip") == "https://radio.example/fip"


@asynccontextmanager
async def owner(address: str, *names: str) -> AsyncGenerator[MessageBus]:
    bus = await MessageBus(bus_address=address).connect()
    try:
        for name in names:
            _ = await bus.request_name(name)
        yield bus
    finally:
        bus.disconnect()


async def test_a_name_nobody_holds_is_free(bus: str) -> None:
    assert await SessionBus(timeout=5.0, address=bus).presence(ACTIONS) == Presence(name=NAME, running=False, strays=())


async def test_a_name_held_by_a_program_is_owned(bus: str) -> None:
    async with owner(bus, NAME):
        assert await SessionBus(timeout=5.0, address=bus).presence(ACTIONS) == Presence(
            name=NAME, running=True, strays=()
        )


async def test_a_second_instance_of_the_tool_is_reported_as_a_stray(bus: str) -> None:
    async with owner(bus, NAME), owner(bus, f"{NAME}.instance42"):
        presence = await SessionBus(timeout=5.0, address=bus).presence(ACTIONS)
    assert presence == Presence(name=NAME, running=True, strays=(f"{NAME}.instance42",))


async def test_an_instance_name_held_by_the_program_holding_the_name_is_no_stray(bus: str) -> None:
    async with owner(bus, NAME, f"{NAME}.instance42"):
        presence = await SessionBus(timeout=5.0, address=bus).presence(ACTIONS)
    assert presence == Presence(name=NAME, running=True, strays=())


async def test_an_instance_of_a_tool_whose_name_is_free_is_a_stray(bus: str) -> None:
    async with owner(bus, f"{NAME}.instance42"):
        presence = await SessionBus(timeout=5.0, address=bus).presence(ACTIONS)
    assert presence == Presence(name=NAME, running=False, strays=(f"{NAME}.instance42",))


async def test_an_instance_name_gone_before_its_owner_is_read_is_skipped(bus: str) -> None:
    async with owner(bus, f"{NAME}.instance42") as connection:
        owners = await owners_of(connection, (f"{NAME}.instance41", f"{NAME}.instance42"))
    assert owners == ((f"{NAME}.instance42", connection.unique_name),)


@dataclass(frozen=True, slots=True, kw_only=True)
class RefusingBus:
    error: str

    async def call(self, message: Message, /) -> Message:
        return Message(
            message_type=MessageType.ERROR,
            error_name=self.error,
            reply_serial=1,
            signature="s",
            body=[f"refused {message.member}"],
        )


async def test_an_owner_the_bus_refuses_to_look_up_fails() -> None:
    with pytest.raises(DBusError, match="GetNameOwner"):
        _ = await owners_of(RefusingBus(error="org.freedesktop.DBus.Error.AccessDenied"), (NAME,))


async def test_a_name_the_bus_refuses_says_why(bus: str) -> None:
    outcome = await SessionBus(timeout=5.0, address=bus).taken("it's")
    assert outcome == Failed(reason="org.freedesktop.DBus.Error.MatchRuleInvalid: the bus refused AddMatch")


async def test_a_look_on_an_unreachable_bus_says_so(tmp_path: Path) -> None:
    outcome = await SessionBus(timeout=5.0, address=f"unix:path={tmp_path / 'absent'}").presence(ACTIONS)
    assert isinstance(outcome, Failed)
    assert outcome.reason.startswith("session bus unreachable: ")


async def test_a_bus_that_does_not_answer_fails_in_time(tmp_path: Path) -> None:
    path = tmp_path / "silent"
    async with await anyio.create_unix_listener(path):
        outcome = await SessionBus(timeout=0.02, address=f"unix:path={path}").presence(ACTIONS)
    assert outcome == Failed(reason="the session bus did not answer in time")


async def test_a_name_already_held_is_claimed(bus: str) -> None:
    async with owner(bus, NAME):
        assert await SessionBus(timeout=5.0, address=bus).taken(NAME) == Done(value=None)


def spotting(seen: anyio.Event) -> Callable[[Message], bool]:
    def handle(message: Message) -> bool:
        spied = message.message_type is MessageType.METHOD_CALL
        if spied and message.member == "AddMatch" and NAME in str(message.body):
            seen.set()
        return spied

    return handle


@asynccontextmanager
async def subscriptions(address: str) -> AsyncGenerator[anyio.Event]:
    spy = await MessageBus(bus_address=address).connect()
    seen = anyio.Event()
    spy.add_message_handler(spotting(seen))
    rule = "type='method_call',interface='org.freedesktop.DBus',member='AddMatch'"
    _ = await spy.call(
        Message(
            destination=BUS,
            path=BUS_PATH,
            interface=MONITORING,
            member="BecomeMonitor",
            signature="asu",
            body=[[rule], 0],
        )
    )
    try:
        yield seen
    finally:
        spy.disconnect()


async def test_a_name_taken_while_waiting_is_claimed(bus: str) -> None:
    claims: list[object] = []
    names = SessionBus(timeout=5.0, address=bus)

    async def claim() -> None:
        claims.append(await names.taken(NAME))

    async with subscriptions(bus) as subscribed, owner(bus) as player, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(claim)
        with anyio.fail_after(5):
            await subscribed.wait()
        _ = await player.request_name(NAME)
    assert claims == [Done(value=None)]


async def test_a_name_nobody_takes_in_time_fails(bus: str) -> None:
    async with owner(bus, "org.example.Other"):
        outcome = await SessionBus(timeout=0.02, address=bus).taken(NAME)
    assert outcome == Failed(reason=f"{NAME} was not taken within 0.02 s: the program cannot be driven")


async def test_a_claim_on_an_unreachable_bus_says_so(tmp_path: Path) -> None:
    outcome = await SessionBus(timeout=5.0, address=f"unix:path={tmp_path / 'absent'}").taken(NAME)
    assert isinstance(outcome, Failed)
    assert outcome.reason.startswith("session bus unreachable: ")
