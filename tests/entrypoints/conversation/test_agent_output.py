import json
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_assistant import ports
from aican_kernel.bus import Bus
from aican_kernel.events import Failed, Ready
from anyio.abc import SocketStream
from anyio.streams.buffered import BufferedByteReceiveStream

from aican.configuration.settings import AgentOutputSettings
from aican.entrypoints.conversation.agent_output import opened_agent_output

pytestmark = pytest.mark.anyio

NOW: Final = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
WAIT: Final = 5.0

type Tell = Callable[[ports.AgentOutput], None]


def now() -> datetime:
    return NOW


def said(text: str, conversation: str = "c") -> ports.AgentOutput:
    return ports.AgentOutput(conversation=conversation, directory="/work", params={"text": text})


def text_of(line: str) -> str:
    return cast("str", json.loads(line)["params"]["text"])


def settings_of(**values: object) -> AgentOutputSettings:
    return AgentOutputSettings.model_validate({"history": True, **values})


@asynccontextmanager
async def opened(home: Path, settings: AgentOutputSettings, bus: Bus | None = None) -> AsyncGenerator[Tell]:
    publish = (bus or Bus(buffer=16)).publish
    with anyio.fail_after(WAIT):
        async with opened_agent_output(settings, home / "history", now, publish) as tell:
            await anyio.wait_all_tasks_blocked()
            yield tell


async def lines_of(path: Path) -> list[str]:
    return [text_of(line) for line in (await anyio.Path(path).read_text(encoding="utf-8")).splitlines()]


async def eventually(done: Callable[[], Awaitable[bool]]) -> bool:
    while True:
        if await done():
            return True
        await anyio.sleep(0.01)


async def emptied(path: Path) -> bool:
    return not await anyio.Path(path).read_text(encoding="utf-8")


async def connected(path: Path) -> SocketStream:
    while True:
        try:
            return await anyio.connect_unix(path)
        except OSError:
            await anyio.sleep(0.01)


async def test_what_the_agent_says_is_kept_without_any_output(tmp_path: Path) -> None:
    async with opened(tmp_path, settings_of()) as tell:
        tell(said("one"))
        tell(said("two"))
    assert await lines_of(tmp_path / "history" / "c.jsonl") == ["one", "two"]


async def test_nothing_is_written_unless_the_history_is_turned_on(tmp_path: Path) -> None:
    async with opened(tmp_path, settings_of(history=False)) as tell:
        tell(said("one"))
    assert [path async for path in anyio.Path(tmp_path).iterdir()] == []


async def test_an_output_is_sent_what_comes_without_a_history(tmp_path: Path) -> None:
    settings = settings_of(history=False, adapters=("file",), file={"path": str(tmp_path / "said")})
    async with opened(tmp_path, settings) as tell:
        tell(said("one"))
        _ = await eventually(anyio.Path(tmp_path / "said").exists)
    assert await lines_of(tmp_path / "said") == ["one"]


async def test_the_conversations_older_than_the_retention_are_deleted_at_the_start(tmp_path: Path) -> None:
    await anyio.Path(tmp_path / "history").mkdir()
    old = '{"params": {"_meta": {"aican/at": "2026-12-09T09:00:00+00:00"}}}\n'
    _ = await anyio.Path(tmp_path / "history" / "old.jsonl").write_text(old, encoding="utf-8")
    async with opened(tmp_path, settings_of(retention=1)):
        assert await eventually(lambda: emptied(tmp_path / "history" / "old.jsonl"))


async def test_an_output_named_in_the_settings_is_sent_what_the_agent_says(tmp_path: Path) -> None:
    async with opened(tmp_path, settings_of(adapters=("file",), file={"path": str(tmp_path / "said")})) as tell:
        tell(said("one"))
        _ = await eventually(anyio.Path(tmp_path / "said").exists)
    assert await lines_of(tmp_path / "said") == ["one"]


async def test_an_output_that_fails_leaves_the_history_as_it_is(tmp_path: Path) -> None:
    async with opened(tmp_path, settings_of(adapters=("file",), file={"path": str(tmp_path)})) as tell:
        tell(said("one"))
        tell(said("two"))
    assert await lines_of(tmp_path / "history" / "c.jsonl") == ["one", "two"]


async def test_an_output_that_fails_is_told_on_the_bus(tmp_path: Path) -> None:
    bus = Bus(buffer=16)
    settings = settings_of(adapters=("file",), file={"path": str(tmp_path)})
    async with bus.subscribed(Failed) as failures, opened(tmp_path, settings, bus) as tell:
        tell(said("one"))
        assert (await failures.receive()).brick == "agent_output"


async def test_an_output_that_works_is_told_ready_on_the_bus(tmp_path: Path) -> None:
    bus = Bus(buffer=16)
    settings = settings_of(adapters=("file",), file={"path": str(tmp_path / "said")})
    async with bus.subscribed(Ready) as readies, opened(tmp_path, settings, bus):
        assert (await readies.receive()).brick == "agent_output"


async def test_an_output_that_fails_is_told_in_the_log(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    async with opened(tmp_path, settings_of(adapters=("missing",))):
        pass
    assert "the output missing of the agent stopped" in caplog.text


async def test_a_program_that_connects_late_gets_the_conversation_from_its_start(tmp_path: Path) -> None:
    settings = settings_of(adapters=("socket",), socket={"path": str(tmp_path / "s")})
    async with opened(tmp_path, settings) as tell:
        tell(said("one"))
        _ = await eventually(anyio.Path(tmp_path / "history" / "c.jsonl").exists)
        async with await connected(tmp_path / "s") as stream:
            lines = BufferedByteReceiveStream(stream)
            tell(said("two"))
            told = [text_of((await lines.receive_until(b"\n", 65_536)).decode()) for _ in range(2)]
    assert told == ["one", "two"]


async def test_a_program_may_ask_for_an_earlier_conversation(tmp_path: Path) -> None:
    settings = settings_of(adapters=("socket",), socket={"path": str(tmp_path / "s")})
    async with opened(tmp_path, settings) as tell:
        tell(said("one", "a"))
        tell(said("two", "b"))
        _ = await eventually(anyio.Path(tmp_path / "history" / "b.jsonl").exists)
        async with await connected(tmp_path / "s") as stream:
            lines = BufferedByteReceiveStream(stream)
            await stream.send(b'{"id": 1, "method": "session/load", "params": {"sessionId": "a"}}\n')
            told = [(await lines.receive_until(b"\n", 65_536)).decode() for _ in range(3)]
    assert {text_of(line) for line in told if "params" in line} == {"one", "two"}
