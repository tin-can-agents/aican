import json
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import cast

import anyio
import pytest

from aican.features.history.abilities.keep_history.domain.message import Message
from aican.features.history.abilities.keep_history.domain.ports import Conversation
from aican.features.history.abilities.keep_history.implementation.keep_history import History

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
WAIT = 5.0


@dataclass(slots=True, kw_only=True)
class Memory:
    kept: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    purges: list[datetime] = field(default_factory=list[datetime])
    purged: anyio.Event = field(default_factory=anyio.Event)
    full: bool = False

    async def keep(self, conversation: str, line: str, /) -> None:
        if self.full:
            raise OSError(28, "No space left on device", "private-name")
        self.kept.setdefault(conversation, []).append(line)

    async def purge(self, before: datetime, /) -> None:
        self.purges.append(before)
        self.purged.set()
        if self.full:
            raise OSError(28, "No space left on device", "private-name")

    async def conversations(self) -> tuple[Conversation, ...]:
        return tuple(Conversation(name=name, directory="/work", updated_at=NOW) for name in self.kept)

    async def read(self, conversation: str, /) -> tuple[str, ...]:
        return tuple(self.kept.get(conversation, []))


type Tell = Callable[[str, str], Awaitable[None]]
type Follow = Callable[[History], AbstractAsyncContextManager[AsyncIterator[str]]]


def history_of(store: Memory, most_behind: int = 10) -> History:
    return History(store=store, now=lambda: NOW, days=7, most_behind=most_behind)


@asynccontextmanager
async def keeping(history: History) -> AsyncGenerator[Tell]:
    told, heard = anyio.create_memory_object_stream[Message](100)

    async def tell(conversation: str, text: str) -> None:
        told.send_nowait(Message(conversation=conversation, directory="/work", at=NOW, params={"text": text}))
        await anyio.wait_all_tasks_blocked()

    async with told, heard, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(history.keep, heard)
        yield tell
        tasks.cancel_scope.cancel()


def text_of(line: str) -> str:
    return cast("str", json.loads(line)["params"]["text"])


async def first(lines: AsyncIterator[str], count: int) -> list[str]:
    with anyio.fail_after(WAIT):
        return [text_of(await anext(lines)) for _ in range(count)]


async def all_of(lines: AsyncIterator[str]) -> list[str]:
    with anyio.fail_after(WAIT):
        return [text_of(line) async for line in lines]


async def joined_late(follow: Follow, count: int) -> list[str]:
    history = history_of(Memory())
    async with keeping(history) as tell:
        await tell("c", "one")
        await tell("c", "two")
        async with follow(history) as lines:
            await tell("c", "three")
            return await first(lines, count)


async def test_a_message_is_kept_in_its_conversation() -> None:
    store = Memory()
    async with keeping(history_of(store)) as tell:
        await tell("c", "one")
    assert [text_of(line) for line in store.kept["c"]] == ["one"]


async def test_who_comes_late_gets_the_current_conversation_then_what_follows() -> None:
    assert await joined_late(History.current, 3) == ["one", "two", "three"]


async def test_who_follows_live_gets_only_what_comes_next() -> None:
    assert await joined_late(History.live, 1) == ["three"]


async def test_who_comes_before_any_conversation_gets_the_first_one() -> None:
    history = history_of(Memory())
    async with keeping(history) as tell, history.current() as lines:
        await tell("c", "one")
        assert await first(lines, 1) == ["one"]


async def test_the_current_conversation_is_the_last_that_spoke() -> None:
    history = history_of(Memory())
    async with keeping(history) as tell:
        await tell("a", "one")
        await tell("b", "two")
        async with history.current() as lines:
            assert await first(lines, 1) == ["two"]


async def test_a_new_conversation_goes_on_for_who_followed_the_previous_one() -> None:
    history = history_of(Memory())
    async with keeping(history) as tell, history.live() as lines:
        await tell("a", "one")
        await tell("b", "two")
        assert await first(lines, 2) == ["one", "two"]


async def test_an_earlier_conversation_can_be_read() -> None:
    history = history_of(Memory())
    async with keeping(history) as tell:
        await tell("a", "one")
        await tell("b", "two")
        assert [text_of(line) for line in await history.earlier("a")] == ["one"]


async def test_the_conversations_kept_are_listed() -> None:
    history = history_of(Memory())
    async with keeping(history) as tell:
        await tell("a", "one")
        await tell("b", "two")
    assert [each.name for each in await history.conversations()] == ["a", "b"]


async def test_who_falls_too_far_behind_gets_what_was_waiting_and_no_more() -> None:
    history = history_of(Memory(), most_behind=2)
    async with keeping(history) as tell, history.live() as lines:
        for text in ("one", "two", "three", "four"):
            await tell("c", text)
        assert await all_of(lines) == ["one", "two"]


async def test_who_falls_behind_does_not_hold_the_others_back() -> None:
    history = history_of(Memory(), most_behind=1)
    async with keeping(history) as tell, history.live(), history.live() as lines:
        await tell("c", "one")
        _ = await first(lines, 1)
        await tell("c", "two")
        assert await first(lines, 1) == ["two"]


async def test_who_left_is_told_nothing_more() -> None:
    store = Memory()
    history = history_of(store)
    async with keeping(history) as tell:
        async with history.live():
            await tell("c", "one")
        await tell("c", "two")
    assert len(store.kept["c"]) == 2


async def test_a_disk_that_fails_does_not_silence_the_outputs() -> None:
    history = history_of(Memory(full=True))
    async with keeping(history) as tell, history.live() as lines:
        await tell("c", "one")
        assert await first(lines, 1) == ["one"]


async def test_a_disk_that_fails_is_told_without_what_was_said(caplog: pytest.LogCaptureFixture) -> None:
    async with keeping(history_of(Memory(full=True))) as tell:
        await tell("private-name", "a secret")
    assert caplog.messages == ["the agent's output could not be kept in the history: No space left on device"]


async def purged(store: Memory) -> None:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(history_of(store).purge_every, 60.0)
        with anyio.fail_after(WAIT):
            await store.purged.wait()
        await anyio.wait_all_tasks_blocked()
        tasks.cancel_scope.cancel()


async def test_what_is_older_than_the_days_kept_is_deleted_at_the_start() -> None:
    store = Memory()
    await purged(store)
    assert store.purges == [NOW - timedelta(days=7)]


async def test_the_old_conversations_are_deleted_again_and_again() -> None:
    store = Memory()
    with anyio.move_on_after(0.1):
        await history_of(store).purge_every(0.0)
    assert len(store.purges) > 1


async def test_old_conversations_that_cannot_be_deleted_are_told(caplog: pytest.LogCaptureFixture) -> None:
    await purged(Memory(full=True))
    assert caplog.messages == ["the old conversations could not be deleted from the history: No space left on device"]
