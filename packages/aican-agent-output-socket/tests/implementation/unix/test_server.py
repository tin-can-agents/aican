import asyncio
import json
import socket
import stat
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_agent_output.ports import Conversation, Feed
from aican_agent_output_socket.implementation.unix.server import Client, SocketServer, welcoming
from aican_testing.agent_output_conformance import EARLIER, ScriptedFeed
from anyio.abc import SocketStream
from anyio.streams.buffered import BufferedByteReceiveStream

pytestmark = pytest.mark.anyio

WAIT: Final = 5.0
SCRIPTED: Final = ScriptedFeed(past=("past",), coming=("live",))

type Answer = dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Lasting:
    scripted: ScriptedFeed

    def live(self) -> AbstractAsyncContextManager[AsyncIterator[str]]:
        return self.scripted.live()

    @asynccontextmanager
    async def current(self) -> AsyncGenerator[AsyncIterator[str]]:
        async with self.scripted.current() as lines:
            yield _then_nothing_more(lines)

    async def earlier(self, conversation: str, /) -> tuple[str, ...]:
        return await self.scripted.earlier(conversation)

    async def conversations(self) -> tuple[Conversation, ...]:
        return await self.scripted.conversations()


async def _then_nothing_more(lines: AsyncIterator[str]) -> AsyncGenerator[str]:
    async for line in lines:
        yield line
    await anyio.sleep_forever()


LASTING: Final = Lasting(scripted=SCRIPTED)


async def _connected(path: Path) -> SocketStream:
    with anyio.fail_after(WAIT):
        while True:
            try:
                return await anyio.connect_unix(path)
            except OSError:
                await anyio.sleep(0.01)


@asynccontextmanager
async def serving(path: Path, feed: Feed = LASTING) -> AsyncGenerator[None]:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(SocketServer(path).follow, feed)
        async with await _connected(path):
            pass
        yield
        tasks.cancel_scope.cancel()


@dataclass(frozen=True, slots=True)
class Program:
    stream: SocketStream
    lines: BufferedByteReceiveStream

    async def read(self) -> str:
        with anyio.fail_after(WAIT):
            return (await self.lines.receive_until(b"\n", 65_536)).decode()

    async def told(self, count: int) -> list[str]:
        return [await self.read() for _ in range(count)]

    async def asked(self, line: str) -> Answer:
        _ = await self.told(2)
        await self.stream.send(f"{line}\n".encode())
        return cast("Answer", json.loads(await self.read()))


@asynccontextmanager
async def program(path: Path) -> AsyncGenerator[Program]:
    async with await anyio.connect_unix(path) as stream:
        yield Program(stream, BufferedByteReceiveStream(stream))


async def answered(path: Path, line: str) -> Answer:
    async with serving(path), program(path) as client:
        return await client.asked(line)


def code_of(answer: Answer) -> int:
    return cast("dict[str, int]", answer["error"])["code"]


async def test_a_program_gets_the_current_conversation_then_what_comes(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        assert await client.told(2) == ["past", "live"]


async def test_two_programs_get_the_same(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"), program(tmp_path / "s") as first, program(tmp_path / "s") as second:
        assert await first.told(2) == await second.told(2)


async def test_a_program_that_left_takes_no_other_with_it(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"):
        async with program(tmp_path / "s"):
            pass
        async with program(tmp_path / "s") as client:
            assert await client.told(2) == ["past", "live"]


async def test_a_program_that_reads_nothing_holds_no_other_back(tmp_path: Path) -> None:
    flood = Lasting(scripted=ScriptedFeed(past=("x" * 60_000,) * 100, coming=()))
    async with serving(tmp_path / "s", flood), program(tmp_path / "s"), program(tmp_path / "s") as client:
        assert len(await client.told(100)) == 100


async def test_a_program_that_only_listens_still_gets_everything(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        await client.stream.send_eof()
        assert await client.told(2) == ["past", "live"]


async def test_a_program_is_let_go_when_the_feed_drops_it(tmp_path: Path) -> None:
    async with serving(tmp_path / "s", SCRIPTED), program(tmp_path / "s") as client:
        _ = await client.told(2)
        with pytest.raises(anyio.IncompleteRead):
            _ = await client.read()


async def test_the_conversations_kept_may_be_asked_for(tmp_path: Path) -> None:
    answer = await answered(tmp_path / "s", '{"id": 1, "method": "session/list"}')
    assert answer["result"] == {
        "sessions": [{"sessionId": EARLIER, "cwd": "/work", "updatedAt": "2026-12-11T09:00:00+00:00"}]
    }


async def test_an_earlier_conversation_is_told_again_then_its_end(tmp_path: Path) -> None:
    load = json.dumps({"id": 1, "method": "session/load", "params": {"sessionId": EARLIER}})
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        _ = await client.told(2)
        await client.stream.send(f"{load}\n".encode())
        assert await client.told(2) == ["past", '{"jsonrpc": "2.0", "id": 1, "result": {}}']


async def test_an_unknown_conversation_is_refused(tmp_path: Path) -> None:
    load = json.dumps({"id": 1, "method": "session/load", "params": {"sessionId": "other"}})
    assert code_of(await answered(tmp_path / "s", load)) == -32002


async def test_a_prompt_is_refused(tmp_path: Path) -> None:
    assert code_of(await answered(tmp_path / "s", '{"id": 1, "method": "session/prompt"}')) == -32601


@pytest.mark.parametrize("line", ["not json", "\x00", "[" * 60_000])
async def test_what_is_not_json_is_refused(tmp_path: Path, line: str) -> None:
    assert code_of(await answered(tmp_path / "s", line)) == -32700


async def test_a_notification_gets_no_answer(tmp_path: Path) -> None:
    lines = '{"method": "session/cancel"}\n{"id": 2, "method": "session/prompt"}'
    assert (await answered(tmp_path / "s", lines))["id"] == 2


async def test_a_request_without_end_is_cut_off(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        _ = await client.told(2)
        await client.stream.send(b"x" * 70_000)
        with pytest.raises((anyio.IncompleteRead, anyio.BrokenResourceError)):
            _ = await client.read()


async def test_only_the_account_of_the_bridge_may_connect(tmp_path: Path) -> None:
    path = tmp_path / "run" / "s"
    async with serving(path):
        modes = [stat.S_IMODE((await anyio.Path(each).stat()).st_mode) for each in (path.parent, path)]
    assert modes == [0o700, 0o600]


async def test_the_socket_is_removed_when_the_bridge_leaves(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"):
        pass
    assert not await anyio.Path(tmp_path / "s").exists()


async def test_a_socket_left_by_a_bridge_that_crashed_is_taken_over(tmp_path: Path) -> None:
    with socket.socket(socket.AF_UNIX) as left:
        left.bind(str(tmp_path / "s"))
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        assert await client.told(1) == ["past"]


async def test_a_socket_another_bridge_serves_is_left_to_it(tmp_path: Path) -> None:
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        with pytest.raises(OSError, match="already in use"):
            await SocketServer(tmp_path / "s").follow(LASTING)
        assert await client.told(1) == ["past"]


async def test_a_program_that_connects_while_the_bridge_leaves_is_let_go() -> None:
    arriving, arrived = anyio.create_memory_object_stream[Client](1)
    arriving.close()
    arrived.close()
    ours, theirs = socket.socketpair()
    with theirs:
        reader, writer = await asyncio.open_connection(sock=ours)
        welcoming(arriving, LASTING)(reader, writer)
        assert writer.is_closing()


async def test_what_the_agent_says_is_not_in_the_log(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG")
    async with serving(tmp_path / "s"), program(tmp_path / "s") as client:
        _ = await client.told(2)
    assert "live" not in caplog.text
