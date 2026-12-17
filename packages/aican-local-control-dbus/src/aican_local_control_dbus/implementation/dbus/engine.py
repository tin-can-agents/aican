import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol, cast, override

import anyio
from aican_kernel.events import Failed
from aican_kernel.problems import Category, Problem
from aican_local_control.ports import LocalControl, Unreached
from dbus_fast import ArgDirection, DBusFastError, ErrorType, Message, MessageType, NameFlag, RequestNameReply
from dbus_fast.aio import MessageBus
from dbus_fast.introspection import Arg, Interface, Method, Node

from aican_local_control_dbus.domain.orders import (
    INTERFACE,
    INTROSPECTABLE,
    NAME,
    PATH,
    Answer,
    Order,
    answer_of,
    choice_of,
    error_name,
    order_of,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable

    from aican_kernel.adapter import Context
    from aican_local_control.choices import TransportChoice
    from aican_local_control.ports import Orders
    from anyio.abc import TaskGroup, TaskStatus

OWNED: Final = frozenset({RequestNameReply.PRIMARY_OWNER, RequestNameReply.ALREADY_OWNER})

logger = logging.getLogger(__name__)


class Sending(Protocol):
    def send(self, msg: Message, /) -> Awaitable[object]: ...


def interface() -> Interface:
    return Interface(
        INTERFACE,
        methods=[
            Method("Cut"),
            Method("Pause"),
            Method("Announce", in_args=[Arg("s", ArgDirection.IN, "sentence"), Arg("s", ArgDirection.IN, "kind")]),
            Method("Resume"),
            Method(
                "ChooseTransport",
                in_args=[Arg("s", ArgDirection.IN, "name")],
                out_args=[
                    Arg("s", ArgDirection.OUT, "outcome"),
                    Arg("s", ArgDirection.OUT, "transport"),
                    Arg("s", ArgDirection.OUT, "reason"),
                    Arg("as", ArgDirection.OUT, "allowed"),
                ],
            ),
        ],
    )


def description() -> str:
    node = Node(
        PATH,
        interfaces=[
            Interface(INTROSPECTABLE, methods=[Method("Introspect", out_args=[Arg("s", ArgDirection.OUT, "data")])]),
            Interface("org.freedesktop.DBus.Peer", methods=[Method("Ping")]),
            interface(),
        ],
    )
    return node.tostring()


def _obeyed(orders: Orders, order: Order) -> str:
    match order:
        case Order.CUT:
            orders.cut()
            return "everything cut"
        case Order.PAUSE:
            orders.pause()
            return "the listening paused"
        case _:
            orders.resume()
            return "the listening resumed"


def _obey(orders: Orders, message: Message, order: Order) -> Message:
    logger.info("local control: %s, as %s asked", _obeyed(orders, order), message.sender)
    return Message.new_method_return(message)


def _announce(orders: Orders, message: Message) -> Message:
    sentence, kind = cast("list[str]", message.body)
    refused = orders.notify(sentence, kind)
    if refused is None:
        logger.info("local control: a %s notification asked by %s: %r", kind, message.sender, sentence)
        return Message.new_method_return(message)
    logger.info("local control: a notification of %s refused: %s", message.sender, refused.reason)
    return Message.new_error(message, error_name(refused.name), refused.reason)


async def _chosen(bus: Sending, orders: Orders, message: Message) -> None:
    (name,) = cast("list[str]", message.body)
    choice = await orders.choose_transport(name)
    logger.info("local control: the transport %s chosen by %s: %s", name, message.sender, choice)
    _ = await bus.send(Message.new_method_return(message, "sssas", list(answer_of(choice))))


def choosing(tasks: TaskGroup, bus: Sending, orders: Orders) -> Callable[[Message], bool]:
    def choose(message: Message) -> bool:
        _ = tasks.start_soon(_chosen, bus, orders, message)
        return True

    return choose


def _answer(orders: Orders, message: Message, choose: Callable[[Message], bool]) -> Message | bool | None:
    match order_of(message.interface, message.member, message.signature):
        case (Order.CUT | Order.PAUSE | Order.RESUME) as order:
            return _obey(orders, message, order)
        case Order.ANNOUNCE:
            return _announce(orders, message)
        case Order.CHOOSE_TRANSPORT:
            return choose(message)
        case Order.DESCRIBE:
            return Message.new_method_return(message, "s", [description()])
        case Order.UNKNOWN:
            return Message.new_error(message, ErrorType.UNKNOWN_METHOD, f"{message.member}({message.signature})")
        case _:
            return None


def answering(orders: Orders, choose: Callable[[Message], bool]) -> Callable[[Message], Message | bool | None]:
    def answer(message: Message) -> Message | bool | None:
        if message.message_type is not MessageType.METHOD_CALL or message.path != PATH:
            return None
        logger.info("local control: %s.%s called by %s", message.interface, message.member, message.sender)
        return _answer(orders, message, choose)

    return answer


async def _until_gone(bus: MessageBus) -> None:
    try:
        await bus.wait_for_disconnect()
    except (OSError, EOFError, DBusFastError) as error:
        logger.warning("local control is off: the session bus went away (%r)", error)


@dataclass(frozen=True, slots=True, kw_only=True)
class DbusLocalControl(LocalControl):
    bus: MessageBus
    context: Context

    async def _failed(self, category: Category, message: str) -> None:
        problem = Problem(category=category, message=message, detail=NAME)
        await self.context.publish(Failed(brick=self.context.brick, problem=problem))

    @override
    async def serve(self, orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        async with anyio.create_task_group() as choices:
            self.bus.add_message_handler(answering(orders, choosing(choices, self.bus, orders)))
            await self._served(task_status)
            choices.cancel_scope.cancel()

    async def _served(self, task_status: TaskStatus[None]) -> None:
        if await self.bus.request_name(NAME, NameFlag.DO_NOT_QUEUE) not in OWNED:
            logger.warning("local control is off: another program, maybe another bridge, owns %s", NAME)
            await self._failed(Category.COULD_NOT_START, "another program owns the name of the bridge")
            task_status.started()
            return
        logger.info("local control listens on the session bus as %s", NAME)
        task_status.started()
        await _until_gone(self.bus)
        await self._failed(Category.STOPPED_WHILE_RUNNING, "the session bus went away")

    @override
    async def pause_listening(self) -> Unreached | None:
        return await self._asked("Pause")

    @override
    async def resume_listening(self) -> Unreached | None:
        return await self._asked("Resume")

    @override
    async def choose_transport(self, name: str, /) -> TransportChoice | Unreached:
        reply = await self.bus.call(
            Message(
                destination=NAME, path=PATH, interface=INTERFACE, member="ChooseTransport", signature="s", body=[name]
            )
        )
        if reply.message_type is MessageType.ERROR:
            return Unreached(reason=f"no bridge answers as {NAME}: {reply.error_name}")
        return choice_of(cast("Answer", tuple(cast("list[object]", reply.body))))

    async def _asked(self, member: str) -> Unreached | None:
        reply = await self.bus.call(Message(destination=NAME, path=PATH, interface=INTERFACE, member=member))
        if reply.message_type is MessageType.ERROR:
            return Unreached(reason=f"no bridge answers as {NAME}: {reply.error_name}")
        return None


@asynccontextmanager
async def opened_control(address: str | None, context: Context) -> AsyncGenerator[DbusLocalControl]:
    try:
        bus = await MessageBus(bus_address=address).connect()
    except (DBusFastError, ValueError) as error:
        raise OSError(str(error)) from error
    try:
        yield DbusLocalControl(bus=bus, context=context)
    finally:
        bus.disconnect()
