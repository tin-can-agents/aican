import logging
import math
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast

import anyio
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem
from dbus_fast import DBusFastError, Message, MessageFlag, MessageType, Variant
from dbus_fast.aio import MessageBus

from aican_tool_watch_dbus.domain.rules import match_rules
from aican_tool_watch_dbus.domain.signals import BUS, PROPERTIES, Followed, Signal, followed_members, signal

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Context
    from anyio.abc import TaskStatus
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

BUS_PATH: Final = "/org/freedesktop/DBus"

logger = logging.getLogger(__name__)


class Activity(Protocol):
    @property
    def interface(self) -> str: ...
    @property
    def member(self) -> str: ...


class Read(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def path(self) -> str: ...
    @property
    def activity(self) -> Activity: ...
    @property
    def fresh(self) -> bool: ...


class Watching(Protocol):
    def destinations(self) -> tuple[str, ...]: ...
    def activities(self) -> tuple[Activity, ...]: ...
    def watches(self, name: str, /) -> bool: ...
    def owner_changed(self, name: str, owner: str, /, *, fresh: bool) -> tuple[Read, ...]: ...
    def status_read(self, name: str, status: str, /, *, fresh: bool) -> None: ...
    def status_changed(self, owner: str, path: str, interface: str, status: str, /) -> None: ...


def _rules(watching: Watching) -> tuple[str, ...]:
    return match_rules(watching.destinations(), (activity.interface for activity in watching.activities()))


def _bus_call(member: str, signature: str = "", body: list[object] | None = None) -> Message:
    return Message(destination=BUS, path=BUS_PATH, interface=BUS, member=member, signature=signature, body=body or [])


def _properties_changed(watching: Watching, message: Message) -> None:
    interface, changed, _ = cast("tuple[str, dict[str, Variant], list[str]]", cast("object", message.body))
    followed = (Followed(each.interface, each.member) for each in watching.activities())
    for member in followed_members(followed, interface, changed):
        status = cast("object", changed[member].value)
        watching.status_changed(message.sender or "", message.path or "", interface, str(status))


def signal_handler(watching: Watching, owners: MemoryObjectSendStream[tuple[str, str]]) -> Callable[[Message], None]:
    def handle(message: Message) -> None:
        if message.message_type is not MessageType.SIGNAL:
            return
        told = signal(message.sender, message.interface, message.member)
        if told is Signal.OWNER_CHANGED:
            name, _, owner = cast("list[str]", message.body)
            owners.send_nowait((name, owner))
        elif told is Signal.PROPERTIES_CHANGED:
            _properties_changed(watching, message)

    return handle


async def _answer(bus: MessageBus, message: Message) -> Message | None:
    reply = await bus.call(message)
    if reply.message_type is MessageType.ERROR:
        logger.info("watched tools: %s of %s refused (%s)", message.member, message.destination, reply.error_name)
        return None
    return reply


async def _read(bus: MessageBus, watching: Watching, read: Read) -> None:
    message = Message(
        destination=read.name,
        path=read.path,
        interface=PROPERTIES,
        member="Get",
        signature="ss",
        body=[read.activity.interface, read.activity.member],
        flags=MessageFlag.NO_AUTOSTART,
    )
    reply = await _answer(bus, message)
    if reply is None:
        return
    (value,) = cast("list[Variant]", reply.body)
    watching.status_read(read.name, str(cast("object", value.value)), fresh=read.fresh)


async def _owner(bus: MessageBus, name: str) -> str:
    reply = await _answer(bus, _bus_call("GetNameOwner", "s", [name]))
    return "" if reply is None else cast("list[str]", reply.body)[0]


async def _listed(bus: MessageBus, watching: Watching) -> tuple[Read, ...]:
    reply = await _answer(bus, _bus_call("ListNames"))
    names = [] if reply is None else cast("list[list[str]]", reply.body)[0]
    watched = [name for name in names if watching.watches(name)]
    reads = [read for name in watched for read in watching.owner_changed(name, await _owner(bus, name), fresh=False)]
    return tuple(reads)


async def _follow(
    bus: MessageBus, watching: Watching, owners: MemoryObjectReceiveStream[tuple[str, str]], reads: tuple[Read, ...]
) -> None:
    for read in reads:
        await _read(bus, watching, read)
    async for name, owner in owners:
        for read in watching.owner_changed(name, owner, fresh=True):
            await _read(bus, watching, read)


async def _until_gone(bus: MessageBus) -> None:
    try:
        await bus.wait_for_disconnect()
    except (OSError, EOFError, DBusFastError) as error:
        logger.warning("watched tools: off, the session bus went away (%r)", error)


@dataclass(frozen=True, slots=True, kw_only=True)
class Connection:
    bus: MessageBus
    context: Context

    async def serve(self, watching: Watching, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        sending, receiving = anyio.create_memory_object_stream[tuple[str, str]](math.inf)
        with sending, receiving:
            self.bus.add_message_handler(signal_handler(watching, sending))
            for rule in _rules(watching):
                _ = await _answer(self.bus, _bus_call("AddMatch", "s", [rule]))
            reads = await _listed(self.bus, watching)
            task_status.started()
            async with anyio.create_task_group() as tasks:
                _ = tasks.start_soon(_follow, self.bus, watching, receiving, reads)
                await _until_gone(self.bus)
                tasks.cancel_scope.cancel()
        problem = Problem(category=Category.STOPPED_WHILE_RUNNING, message="the session bus went away", detail=BUS)
        await self.context.publish(Failed(brick=self.context.brick, problem=problem))


@asynccontextmanager
async def opened_watch(address: str | None, context: Context) -> AsyncGenerator[Connection]:
    try:
        bus = await MessageBus(bus_address=address).connect()
    except (DBusFastError, ValueError) as error:
        raise OSError(str(error)) from error
    try:
        yield Connection(bus=bus, context=context)
    finally:
        bus.disconnect()
