import secrets
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import pytest
from aican_testing.session_bus import running_bus
from aican_tool_call.ports import Done, Failed, Method, Property
from aican_tool_call_dbus.implementation.dbus.engine import SessionBus
from dbus_fast import Message, MessageType, Variant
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
    outcome = await SessionBus(timeout=5.0, address=bus).call(SEEK, (5,))
    service.disconnect()
    assert (outcome, player.received) == (Done(value=None), [("Seek", [5])])


async def test_what_a_method_returns_comes_back_as_json(bus: str) -> None:
    service = await served(bus, Player())
    values: tuple[object, ...] = ({"xesam:title": "Song", "xesam:trackNumber": 3},)
    outcome = await SessionBus(timeout=5.0, address=bus).call(METADATA, values)
    service.disconnect()
    assert outcome == Done(value={"xesam:title": "Song", "xesam:trackNumber": 3})


async def test_a_list_of_variants_reaches_the_application(bus: str) -> None:
    player = Player()
    service = await served(bus, player)
    outcome = await SessionBus(timeout=5.0, address=bus).call(QUEUE, (["Song", 3],))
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
    outcome = await SessionBus(timeout=5.0, address=bus).call(SEEK, (5,))
    assert outcome == Failed(reason="the application is not running: launch it first")


async def test_an_error_of_the_application_is_said(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).call(BROKEN, ())
    service.disconnect()
    assert outcome == Failed(reason="org.example.Error.Broken: broken")


async def test_an_answer_of_another_type_than_described_is_refused(bus: str) -> None:
    service = await served(bus, Player())
    outcome = await SessionBus(timeout=5.0, address=bus).call(LIAR, ())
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
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").call(SEEK, ("5",))
    assert outcome == Failed(reason="'5' cannot be passed as the D-Bus type x")


async def test_a_value_of_the_wrong_type_is_refused_before_the_bus() -> None:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").write(SET_VOLUME, "loud")
    assert outcome == Failed(reason="'loud' cannot be passed as the D-Bus type d")


def asking(signature: str) -> Method:
    return Method(destination=VLC, path=PATH, interface=PLAYER, member="Ask", signature=signature, returns="")


async def refusal(signature: str, *arguments: object) -> str:
    outcome = await SessionBus(timeout=5.0, address="unix:abstract=nowhere").call(asking(signature), arguments)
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
