from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast

import anyio
from dbus_fast import DBusError, DBusFastError, Message, MessageType
from dbus_fast.aio import MessageBus

from aican.features.control.abilities.serve_tools.domain.one_instance import (
    Presence,
    instances_of,
    presence_of,
)
from aican.features.control.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

BUS: Final = "org.freedesktop.DBus"
BUS_PATH: Final = "/org/freedesktop/DBus"
NO_OWNER: Final = "org.freedesktop.DBus.Error.NameHasNoOwner"


class Caller(Protocol):
    async def call(self, message: Message, /) -> Message: ...


async def _ask(bus: Caller, member: str, signature: str, body: list[object]) -> list[object]:
    reply = await bus.call(
        Message(destination=BUS, path=BUS_PATH, interface=BUS, member=member, signature=signature, body=body)
    )
    if reply.message_type is MessageType.ERROR:
        raise DBusError(reply.error_name or BUS, f"the bus refused {member}")
    return cast("list[object]", reply.body)


async def _owned(bus: MessageBus, name: str) -> bool:
    (owned,) = await _ask(bus, "NameHasOwner", "s", [name])
    return owned is True


async def _owner(bus: Caller, name: str) -> str:
    (owner,) = await _ask(bus, "GetNameOwner", "s", [name])
    return cast("str", owner)


async def _held(bus: Caller, name: str) -> tuple[tuple[str, str], ...]:
    try:
        return ((name, await _owner(bus, name)),)
    except DBusError as error:
        if error.type != NO_OWNER:
            raise
        return ()


async def owners_of(bus: Caller, names: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    return tuple([each for name in names for each in await _held(bus, name)])


def _taken(name: str, event: anyio.Event) -> Callable[[Message], None]:
    def handle(message: Message) -> None:
        changed = message.message_type is MessageType.SIGNAL and message.member == "NameOwnerChanged"
        if changed and cast("list[str]", message.body)[0] == name and cast("list[str]", message.body)[2]:
            event.set()

    return handle


def _rule(name: str) -> str:
    return f"type='signal',sender='{BUS}',interface='{BUS}',member='NameOwnerChanged',arg0='{name}'"


@dataclass(frozen=True, slots=True, kw_only=True)
class BusNames:
    timeout: float
    address: str | None = None

    async def _on_bus[T](self, run: Callable[[MessageBus], Awaitable[T]], late: str) -> T | Failed:
        try:
            with anyio.fail_after(self.timeout):
                bus = await MessageBus(bus_address=self.address).connect()
                try:
                    return await run(bus)
                finally:
                    bus.disconnect()
        except TimeoutError:
            return Failed(reason=late)
        except DBusError as error:
            return Failed(reason=f"{error.type}: {error.text}")
        except (OSError, EOFError, DBusFastError) as error:
            return Failed(reason=f"session bus unreachable: {error!r}")

    async def presence(self, name: str, /) -> Presence | Failed:
        async def run(bus: MessageBus) -> Presence:
            owner = await _owner(bus, name) if await _owned(bus, name) else None
            (names,) = await _ask(bus, "ListNames", "", [])
            instances = instances_of(name, tuple(cast("list[str]", names)))
            return presence_of(await owners_of(bus, instances), owner=owner)

        return await self._on_bus(run, "the session bus did not answer in time")

    async def claimed(self, name: str, /) -> Outcome:
        async def run(bus: MessageBus) -> Outcome:
            taken = anyio.Event()
            bus.add_message_handler(_taken(name, taken))
            _ = await _ask(bus, "AddMatch", "s", [_rule(name)])
            if not await _owned(bus, name):
                await taken.wait()
            return Done(value=None)

        return await self._on_bus(run, f"{name} was not taken within {self.timeout} s: the program cannot be driven")
