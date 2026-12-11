from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_tool_call.ports import Done, Failed
from dbus_fast import (
    ArgDirection,
    DBusError,
    DBusFastError,
    MessageFlag,
    PropertyAccess,
    SignatureTree,
    Variant,
    introspection,
)
from dbus_fast.aio import MessageBus

from aican_tool_call_dbus.domain import failures, values
from aican_tool_call_dbus.domain.answers import json_value
from aican_tool_call_dbus.domain.naming import snake_case

if TYPE_CHECKING:
    from collections.abc import Sequence

    from aican_tool_call.ports import Method, Outcome, Property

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

    async def call(self, method: Method, arguments: tuple[object, ...], /) -> Outcome:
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
