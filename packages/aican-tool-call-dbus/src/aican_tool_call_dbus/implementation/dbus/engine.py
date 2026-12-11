from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, assert_never, cast

import anyio
from aican_tool_call.ports import Done, Failed, NoOpening
from dbus_fast import (
    ArgDirection,
    DBusError,
    DBusFastError,
    Message,
    MessageFlag,
    MessageType,
    PropertyAccess,
    SignatureTree,
    Variant,
    introspection,
)
from dbus_fast.aio import MessageBus

from aican_tool_call_dbus.domain import actions, failures, values
from aican_tool_call_dbus.domain.answers import json_value
from aican_tool_call_dbus.domain.instances import instances_of, name_of, opening, presence_of
from aican_tool_call_dbus.domain.naming import snake_case

if TYPE_CHECKING:
    from collections.abc import Sequence

    from aican_tool_call.ports import Action, Call, Outcome, Presence

    from aican_tool_call_dbus.domain.actions import Carried, Method, Property
    from aican_tool_call_dbus.domain.answers import Answer

type Proxied = Callable[..., Awaitable[object]]
type Run = Callable[[Proxied], Awaitable[object]]


@dataclass(frozen=True, slots=True)
class Reading:
    def integer(self, text: str, /) -> int | None:
        try:
            return int(text)
        except ValueError:
            return None

    def double(self, text: str, /) -> float | None:
        try:
            return float(text)
        except ValueError:
            return None

    def is_signature(self, text: str, /) -> bool:
        try:
            _ = SignatureTree(text)
        except DBusFastError, ValueError:
            return False
        return True


READING: Final = Reading()


def _unboxed(value: object) -> object:
    match value:
        case values.Boxed():
            return Variant(value.signature, value.value)
        case list():
            return [_unboxed(each) for each in cast("list[object]", value)]
        case dict():
            return {key: _unboxed(each) for key, each in cast("dict[object, object]", value).items()}
        case _:
            return value


def _sendable(kinds: Sequence[values.Kind], given: tuple[object, ...]) -> list[object] | Failed:
    try:
        converted = values.together(
            values.carried(READING, kind, cast("values.Json", value)) for kind, value in zip(kinds, given, strict=True)
        )
        if isinstance(converted, values.NotCarried):
            return Failed(reason=values.reason_of(converted))
        return [_unboxed(each) for each in converted]
    except ValueError as error:
        return Failed(reason=str(error))


def _arguments(signature: str, direction: ArgDirection) -> list[introspection.Arg]:
    return [introspection.Arg(each, direction) for each in SignatureTree(signature).types]


def _method_node(method: Method) -> introspection.Node:
    described = introspection.Method(
        method.member,
        in_args=_arguments(method.signature, ArgDirection.IN),
        out_args=_arguments(method.returns, ArgDirection.OUT),
    )
    return introspection.Node(interfaces=[introspection.Interface(method.interface, methods=[described])])


def _property_node(asked: Property, access: PropertyAccess) -> introspection.Node:
    described = introspection.Property(asked.name, asked.signature, access)
    return introspection.Node(interfaces=[introspection.Interface(asked.interface, properties=[described])])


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


def _taking(name: str, event: anyio.Event) -> Callable[[Message], None]:
    def handle(message: Message) -> None:
        changed = message.message_type is MessageType.SIGNAL and message.member == "NameOwnerChanged"
        if changed and cast("list[str]", message.body)[0] == name and cast("list[str]", message.body)[2]:
            event.set()

    return handle


def _rule(name: str) -> str:
    return f"type='signal',sender='{BUS}',interface='{BUS}',member='NameOwnerChanged',arg0='{name}'"


def uri_of(target: str) -> str:
    return Path(target).as_uri() if target.startswith("/") else target


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionBus:
    timeout: float
    address: str | None = None

    async def _run(self, target: Method | Property, node: introspection.Node, member: str, run: Run) -> Outcome:
        try:
            with anyio.fail_after(self.timeout):
                bus = await MessageBus(bus_address=self.address).connect()
                try:
                    interface = bus.get_proxy_object(target.destination, target.path, node).get_interface(
                        node.interfaces[0].name
                    )
                    value = await run(cast("Proxied", getattr(interface, member)))
                finally:
                    bus.disconnect()
        except TimeoutError:
            return Failed(reason="no answer in time")
        except DBusError as error:
            return Failed(reason=failures.reason_of(error.type, error.text))
        except (OSError, EOFError, DBusFastError) as error:
            return Failed(reason=f"session bus unreachable: {error!r}")
        return Done(value=json_value(cast("Answer", value)))

    async def called(self, method: Method, arguments: tuple[object, ...], /) -> Outcome:
        sent = _sendable(SignatureTree(method.signature).types, arguments)
        if isinstance(sent, Failed):
            return sent
        member = f"call_{snake_case(method.member)}"

        async def run(proxied: Proxied) -> object:
            return await proxied(*sent, flags=MessageFlag.NO_AUTOSTART, unpack_variants=True)

        return await self._run(method, _method_node(method), member, run)

    async def read(self, read: Property, /) -> Outcome:
        async def run(getter: Proxied) -> object:
            return await getter(flags=MessageFlag.NO_AUTOSTART, unpack_variants=True)

        member = f"get_{snake_case(read.name)}"
        return await self._run(read, _property_node(read, PropertyAccess.READ), member, run)

    async def write(self, written: Property, value: object, /) -> Outcome:
        sent = _sendable(SignatureTree(written.signature).types[:1], (value,))
        if isinstance(sent, Failed):
            return sent

        async def run(setter: Proxied) -> object:
            return await setter(*sent)

        member = f"set_{snake_case(written.name)}"
        return await self._run(written, _property_node(written, PropertyAccess.WRITE), member, run)

    async def _carried(self, carried: Carried) -> Outcome:
        match carried:
            case actions.MethodCall(method=method, values=arguments):
                return await self.called(method, arguments)
            case actions.Reading(target=target):
                return await self.read(target)
            case actions.Writing(target=target, value=value):
                return await self.write(target, value)
            case _:
                assert_never(carried)

    async def call(self, call: Call, /) -> Outcome:
        asked = actions.carried(call)
        return asked if isinstance(asked, Failed) else await self._carried(asked)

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

    async def presence(self, commands: tuple[Action, ...], /) -> Presence | Failed:
        name = name_of(commands)
        if name is None:
            return Failed(reason="none of its accepted commands names an application on the session bus")

        async def run(bus: MessageBus) -> Presence:
            owner = await _owner(bus, name) if await _owned(bus, name) else None
            (names,) = await _ask(bus, "ListNames", "", [])
            instances = instances_of(name, tuple(cast("list[str]", names)))
            return presence_of(name, await owners_of(bus, instances), owner=owner)

        return await self._on_bus(run, "the session bus did not answer in time")

    async def taken(self, name: str, /) -> Outcome:
        async def run(bus: MessageBus) -> Outcome:
            taken = anyio.Event()
            bus.add_message_handler(_taking(name, taken))
            _ = await _ask(bus, "AddMatch", "s", [_rule(name)])
            if not await _owned(bus, name):
                await taken.wait()
            return Done(value=None)

        return await self._on_bus(run, f"{name} was not taken within {self.timeout} s: the program cannot be driven")

    async def open_targets(self, commands: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening:
        call = opening(commands, tuple(map(uri_of, targets)))
        return NoOpening() if call is None else await self.called(call.method, call.values)
