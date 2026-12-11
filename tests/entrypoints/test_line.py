from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import anyio
import pytest

from aican.entrypoints.line import Line
from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt

pytestmark = pytest.mark.anyio

HELLO = Prompt(text="Hello.", interrupted=False, failure=None)
PATIENCE = 5.0


@dataclass(slots=True)
class FakeAssistant:
    done: list[str] = field(default_factory=list[str])

    async def prompt(self, prompt: Prompt, /) -> None:
        self.done.append(f"prompted {prompt.text}")

    async def tell(self, text: str, /) -> None:
        self.done.append(f"told {text}")

    async def cancel(self) -> None:
        self.done.append("cancelled")

    async def close(self) -> None:
        self.done.append("closed")


@dataclass(slots=True)
class FakeRefusal:
    hoisted: bool = False

    def hoist(self) -> None:
        self.hoisted = True

    def lower(self) -> bool:
        lowered, self.hoisted = self.hoisted, False
        return lowered


async def everything(line: Line) -> None:
    await line.prompt(HELLO)
    await line.tell("News.")
    await line.cancel()
    await line.close()


def taken_by(assistant: FakeAssistant, refusal: FakeRefusal) -> Line:
    line = Line()
    line.take(assistant, refusal)
    return line


async def test_the_agent_on_the_line_is_reached() -> None:
    assistant = FakeAssistant()
    await everything(taken_by(assistant, FakeRefusal()))
    assert assistant.done == ["prompted Hello.", "told News.", "cancelled", "closed"]


async def test_an_agent_gone_is_not_reached() -> None:
    assistant = FakeAssistant()
    line = taken_by(assistant, FakeRefusal())
    line.free()
    await everything(line)
    assert assistant.done == []


async def test_an_agent_that_was_closed_is_not_reached_again() -> None:
    assistant = FakeAssistant()
    line = taken_by(assistant, FakeRefusal())
    await line.close()
    await everything(line)
    assert assistant.done == ["closed"]


def test_a_stop_refuses_the_tools_of_the_agent_on_the_line() -> None:
    refusal = FakeRefusal()
    taken_by(FakeAssistant(), refusal).hoist()
    assert refusal.hoisted


def test_the_refusal_of_the_agent_on_the_line_is_lowered() -> None:
    assert taken_by(FakeAssistant(), FakeRefusal(hoisted=True)).lower()


def test_without_an_agent_there_is_no_refusal_to_lower() -> None:
    line = Line()
    line.hoist()
    assert not line.lower()


@dataclass(slots=True)
class Conversations:
    line: Line
    endings: list[Callable[[], Awaitable[None]]]
    held: int = 0

    async def __call__(self) -> None:
        ending = self.endings[self.held]
        self.held += 1
        await ending()


async def left() -> None:
    await anyio.lowlevel.checkpoint()


def said_goodbye_then_called(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        await line.close()
        line.call()

    return ending


def called_then_said_goodbye(line: Line) -> Callable[[], Awaitable[None]]:
    async def ending() -> None:
        line.call()
        await line.close()

    return ending


async def conversations_held(*endings: Callable[[Line], Callable[[], Awaitable[None]]]) -> int:
    line = Line()
    conversations = Conversations(line, [ending(line) for ending in endings])
    with anyio.move_on_after(0.1):
        await line.held(conversations)
    return conversations.held


def ended(_line: Line) -> Callable[[], Awaitable[None]]:
    return left


async def test_a_new_call_after_a_goodbye_starts_a_new_conversation() -> None:
    assert await conversations_held(said_goodbye_then_called, ended) == 2


async def test_without_a_new_call_after_a_goodbye_the_bridge_waits() -> None:
    assert await conversations_held(called_then_said_goodbye, ended) == 1


async def test_the_bridge_ends_with_an_agent_that_stops_by_itself() -> None:
    line = Line()
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [left]))
    assert not line.hung_up


async def test_the_bridge_ends_with_a_later_agent_that_stops_by_itself() -> None:
    line = Line()
    with anyio.fail_after(PATIENCE):
        await line.held(Conversations(line, [said_goodbye_then_called(line), left]))
    assert not line.hung_up
