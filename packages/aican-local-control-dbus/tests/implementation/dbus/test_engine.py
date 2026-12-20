from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Final

import anyio
import anyio.lowlevel
import pytest
from aican_kernel.adapter import Context
from aican_kernel.events import Event, Failed
from aican_kernel.problems import Category
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice
from aican_local_control.ports import Orders, Unreached
from aican_local_control_dbus.domain.orders import INTERFACE, NAME, PATH
from aican_local_control_dbus.implementation.dbus.engine import opened_control
from aican_testing.session_bus import running_bus
from anyio.abc import Process
from dbus_fast import Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.introspection import Node

pytestmark = pytest.mark.anyio

PUBLISHED: Final = files("aican_local_control_dbus") / "resources" / f"{NAME}.xml"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def stoppable_bus(tmp_path: Path) -> AsyncIterator[tuple[str, Process]]:
    async with running_bus(tmp_path) as running:
        yield running


@pytest.fixture
def bus(stoppable_bus: tuple[str, Process]) -> str:
    return stoppable_bus[0]


@dataclass(frozen=True, slots=True)
class Refusal:
    name: str
    reason: str


@dataclass(slots=True)
class FakeOrders:
    orders: list[str] = field(default_factory=list[str])

    def cut(self) -> None:
        self.orders.append("cut")

    def pause(self) -> None:
        self.orders.append("pause")

    def resume(self) -> None:
        self.orders.append("resume")

    def notify(self, sentence: str, kind: str, /) -> Refusal | None:
        if kind != "timer":
            return Refusal(name="UnknownKind", reason=f"unknown kind {kind!r}")
        self.orders.append(f"{kind}: {sentence}")
        return None

    async def choose_transport(self, name: str, /) -> TransportChoice:
        await anyio.lowlevel.checkpoint()
        self.orders.append(f"transport: {name}")
        return CHOSEN.get(name, KeptOn(reason=f"{name} could not open"))


CHOSEN: Final[dict[str, TransportChoice]] = {
    "pipewire": SwitchedTo(transport="pipewire"),
    "mumble": AlreadyOn(transport="mumble"),
    "livekit": Disallowed(reason="the running bridge allows only mumble, pipewire"),
}


@dataclass(slots=True)
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)

    def failures(self) -> list[Category]:
        return [event.problem.category for event in self.events if isinstance(event, Failed)]


def context(published: Published) -> Context:
    return Context(brick="local_control", clock=anyio.current_time, publish=published, section=dict)


@asynccontextmanager
async def serving(address: str, orders: Orders, published: Published | None = None) -> AsyncGenerator[MessageBus]:
    async with (
        opened_control(address, context(published or Published())) as control,
        anyio.create_task_group() as tasks,
    ):
        await tasks.start(control.serve, orders)
        client = await MessageBus(bus_address=address).connect()
        yield client
        client.disconnect()
        tasks.cancel_scope.cancel()


def order(member: str, signature: str = "", body: list[object] | None = None) -> Message:
    return Message(
        destination=NAME, path=PATH, interface=INTERFACE, member=member, signature=signature, body=body or []
    )


@dataclass(frozen=True, slots=True)
class Reply:
    kind: MessageType | None
    error: str | None
    body: object


def reply_of(message: Message | None) -> Reply:
    if message is None:
        return Reply(kind=None, error=None, body=None)
    return Reply(kind=message.message_type, error=message.error_name, body=message.body)


async def called(address: str, message: Message) -> tuple[Reply, list[str]]:
    orders = FakeOrders()
    async with serving(address, orders) as client:
        reply = await client.call(message)
    return reply_of(reply), orders.orders


async def test_a_cut_asked_on_the_session_bus_reaches_the_bridge(bus: str) -> None:
    _, orders = await called(bus, order("Cut"))
    assert orders == ["cut"]


@pytest.mark.parametrize(("member", "asked"), [("Pause", "pause"), ("Resume", "resume")])
async def test_a_switch_of_the_listening_asked_on_the_session_bus_reaches_the_bridge(
    bus: str, member: str, asked: str
) -> None:
    reply, orders = await called(bus, order(member))
    assert (reply.kind, orders) == (MessageType.METHOD_RETURN, [asked])


async def test_a_cut_is_answered_once_done(bus: str) -> None:
    reply, _ = await called(bus, order("Cut"))
    assert reply.kind is MessageType.METHOD_RETURN


async def test_a_resume_is_logged_with_its_caller(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await called(bus, order("Resume"))
    assert "local control: the listening resumed, as :1." in caplog.text


async def switched_by_another(address: str) -> tuple[list[Unreached | None], list[str]]:
    orders = FakeOrders()
    async with serving(address, orders), opened_control(address, context(Published())) as other:
        switched = [await other.pause_listening(), await other.resume_listening()]
    return switched, orders.orders


async def test_a_switch_of_the_listening_asked_from_another_program_reaches_the_running_bridge(bus: str) -> None:
    assert await switched_by_another(bus) == ([None, None], ["pause", "resume"])


async def test_without_a_bridge_on_the_session_bus_a_switch_of_the_listening_says_so(bus: str) -> None:
    async with opened_control(bus, context(Published())) as control:
        switched = [await control.pause_listening(), await control.resume_listening()]
    unreached = Unreached(reason=f"no bridge answers as {NAME}: org.freedesktop.DBus.Error.ServiceUnknown")
    assert switched == [unreached, unreached]


async def chosen_by_another(address: str, name: str) -> TransportChoice | Unreached:
    async with serving(address, FakeOrders()), opened_control(address, context(Published())) as other:
        return await other.choose_transport(name)


@pytest.mark.parametrize(
    ("name", "outcome"),
    [
        ("pipewire", SwitchedTo(transport="pipewire")),
        ("mumble", AlreadyOn(transport="mumble")),
        ("livekit", Disallowed(reason="the running bridge allows only mumble, pipewire")),
        ("speakers", KeptOn(reason="speakers could not open")),
    ],
)
async def test_a_choice_of_the_transport_is_answered_with_what_the_bridge_did(
    bus: str, name: str, outcome: TransportChoice
) -> None:
    assert await chosen_by_another(bus, name) == outcome


@pytest.mark.parametrize(("name", "error"), [("livekit", "Disallowed"), ("speakers", "Kept")])
async def test_a_choice_of_the_transport_the_bridge_refuses_is_an_error_with_its_reason(
    bus: str, name: str, error: str
) -> None:
    reply, _ = await called(bus, order("ChooseTransport", "s", [name]))
    assert reply.error == f"{NAME}.Error.{error}"


async def test_without_a_bridge_on_the_session_bus_a_choice_of_the_transport_says_so(bus: str) -> None:
    async with opened_control(bus, context(Published())) as control:
        chosen = await control.choose_transport("pipewire")
    assert chosen == Unreached(reason=f"no bridge answers as {NAME}: org.freedesktop.DBus.Error.ServiceUnknown")


async def chosen_from_an_older_bridge(address: str) -> TransportChoice | Unreached:
    older = await MessageBus(bus_address=address).connect()
    _ = await older.request_name(NAME)
    async with opened_control(address, context(Published())) as control:
        chosen = await control.choose_transport("pipewire")
    older.disconnect()
    return chosen


async def test_a_bridge_older_than_the_choice_of_the_transport_is_told_to_be_started_again(bus: str) -> None:
    assert await chosen_from_an_older_bridge(bus) == Unreached(
        reason="the running bridge ran before this version of Aican was installed; start it again"
    )


async def test_a_choice_of_the_transport_is_logged_with_its_caller_and_outcome(
    bus: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    _ = await chosen_by_another(bus, "pipewire")
    assert "local control: the transport pipewire chosen by :1." in caplog.text


async def test_an_announcement_reaches_the_bridge_with_its_kind(bus: str) -> None:
    _, orders = await called(bus, order("Announce", "ss", ["Your tea is ready.", "timer"]))
    assert orders == ["timer: Your tea is ready."]


async def test_an_announcement_the_bridge_refuses_is_an_error_with_its_reason(bus: str) -> None:
    reply, _ = await called(bus, order("Announce", "ss", ["Your tea is ready.", "alarm"]))
    assert (reply.error, reply.body) == (f"{NAME}.Error.UnknownKind", ["unknown kind 'alarm'"])


async def test_an_announcement_with_other_arguments_is_an_unknown_method(bus: str) -> None:
    reply, _ = await called(bus, order("Announce", "s", ["Your tea is ready."]))
    assert reply.error == "org.freedesktop.DBus.Error.UnknownMethod"


async def test_a_method_the_interface_does_not_have_is_an_unknown_method(bus: str) -> None:
    reply, _ = await called(bus, order("Reload"))
    assert reply.error == "org.freedesktop.DBus.Error.UnknownMethod"


async def test_the_bridge_still_answers_a_ping(bus: str) -> None:
    ping = Message(destination=NAME, path=PATH, interface="org.freedesktop.DBus.Peer", member="Ping")
    reply, _ = await called(bus, ping)
    assert reply.kind is MessageType.METHOD_RETURN


async def test_every_call_is_logged_with_its_caller(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await called(bus, order("Cut"))
    assert f"local control: {INTERFACE}.Cut called by :1." in caplog.text


async def test_an_announcement_refused_is_logged_with_its_reason(bus: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await called(bus, order("Announce", "ss", ["Your tea is ready.", "alarm"]))
    assert "refused: unknown kind 'alarm'" in caplog.text


async def introspected(address: str) -> Node:
    async with serving(address, FakeOrders()) as client:
        return await client.introspect(NAME, PATH)


def members(node: Node) -> list[tuple[str, list[tuple[str | None, str]]]]:
    ours = next(each for each in node.interfaces if each.name == INTERFACE)
    return [(method.name, [(arg.name, arg.type.signature) for arg in method.in_args]) for method in ours.methods]


async def test_the_interface_the_bridge_serves_is_the_one_its_published_description_gives(bus: str) -> None:
    published = Node.parse(PUBLISHED.read_text(encoding="utf-8"))
    assert members(await introspected(bus)) == members(published)


async def test_a_name_owned_by_another_program_leaves_local_control_off(
    bus: str, caplog: pytest.LogCaptureFixture
) -> None:
    other = await MessageBus(bus_address=bus).connect()
    _ = await other.request_name(NAME)
    published = Published()
    async with serving(bus, FakeOrders(), published):
        pass
    other.disconnect()
    assert "local control is off: another program, maybe another bridge, owns" in caplog.text
    assert published.failures() == [Category.COULD_NOT_START]


async def test_a_session_bus_that_goes_away_is_told_as_a_failure(
    stoppable_bus: tuple[str, Process], caplog: pytest.LogCaptureFixture
) -> None:
    address, daemon = stoppable_bus
    published = Published()
    async with opened_control(address, context(published)) as control, anyio.create_task_group() as tasks:
        await tasks.start(control.serve, FakeOrders())
        daemon.terminate()
        _ = await daemon.wait()
    assert "local control is off: the session bus went away" in caplog.text
    assert published.failures() == [Category.STOPPED_WHILE_RUNNING]
