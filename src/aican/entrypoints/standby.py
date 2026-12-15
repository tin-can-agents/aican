import logging
import math
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

import anyio

from aican.entrypoints.commands.session import START
from aican.features.conversation.domain.turn_taking import AgentsChanged, AssistantBusy, AssistantIdle
from aican.features.standby.domain.standby import (
    AgentsAtWork,
    Arrived,
    AwaitGrace,
    Call,
    Departed,
    Event,
    GraceLasted,
    Leave,
    SessionStarted,
    SessionStopped,
    Sleep,
    Spoke,
    TransportChanged,
    TurnRuns,
    Wake,
    asleep,
    step,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, Awaitable, Callable, Generator

    from anyio.abc import TaskGroup
    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

    from aican.features.conversation.domain.turn_taking import Event as ConversationEvent
    from aican.features.standby.domain.standby import Command

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Awake:
    call: Callable[[], None]
    leave: Callable[[], Awaitable[None]]
    grace: Callable[[], float]


class Sentry:
    def __init__(self, telling: MemoryObjectSendStream[Event], told: MemoryObjectReceiveStream[Event]) -> None:
        self._telling: MemoryObjectSendStream[Event] = telling
        self._told: MemoryObjectReceiveStream[Event] = told
        self.woken: anyio.Event = anyio.Event()
        self.asleep: anyio.Event = anyio.Event()
        self.there: frozenset[str] = frozenset()

    def tell(self, event: Event) -> None:
        with suppress(anyio.ClosedResourceError, anyio.BrokenResourceError):
            self._telling.send_nowait(event)

    def arrived(self, speaker: str) -> None:
        self.tell(Arrived(speaker=speaker))

    def departed(self, speaker: str) -> None:
        self.tell(Departed(speaker=speaker))

    def spoke(self) -> None:
        self.tell(Spoke())

    def called(self) -> None:
        self.tell(SessionStarted())

    def transport_changed(self, *, tells_presence: bool) -> None:
        self.tell(TransportChanged(tells_presence=tells_presence))

    def worked(self, event: ConversationEvent) -> None:
        match event:
            case AssistantBusy():
                self.tell(TurnRuns(running=True))
            case AssistantIdle():
                self.tell(TurnRuns(running=False))
            case AgentsChanged(at_work=at_work):
                self.tell(AgentsAtWork(count=at_work))
            case _:
                pass

    async def ordered(self, sessions: AsyncIterable[int]) -> None:
        async for number in sessions:
            self.tell(SessionStarted() if number == START else SessionStopped())

    async def watch(self, awake: Awake, *, tells_presence: bool, there: frozenset[str]) -> None:
        state = asleep(tells_presence=tells_presence, there=there)
        logger.info("the bridge is asleep: nothing is loaded until a communication starts")
        async with anyio.create_task_group() as tasks:
            async for event in self._told:
                state, commands = step(state, event)
                self.there = state.there
                for command in commands:
                    await self._carry_out(command, awake, tasks)

    async def _carry_out(self, command: Command, awake: Awake, tasks: TaskGroup) -> None:
        match command:
            case Wake():
                logger.info("the bridge wakes up")
                self.woken.set()
            case Call():
                awake.call()
            case Leave():
                logger.info("asked to end the session")
                await awake.leave()
            case AwaitGrace(ticket=ticket):
                _ = tasks.start_soon(self._grace, ticket, awake.grace())
            case Sleep():
                logger.info("the bridge goes to sleep")
                self.asleep.set()
            case _:
                assert_never(command)

    async def _grace(self, ticket: int, after: float) -> None:
        await anyio.sleep(after)
        self.tell(GraceLasted(ticket=ticket))


@contextmanager
def standing() -> Generator[Sentry]:
    telling, told = anyio.create_memory_object_stream[Event](math.inf)
    with telling, told:
        yield Sentry(telling, told)
