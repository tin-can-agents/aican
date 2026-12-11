import io
import os
import stat
import sys
from collections.abc import AsyncGenerator, Iterator
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final, override

import pytest
from anyio import BrokenResourceError
from anyio.abc import ByteSendStream

from aican.entrypoints.control.relay import Launch, Relay, relaying, sent_on, through

pytestmark = pytest.mark.anyio

SHOUT: Final = "import sys\nfor line in sys.stdin: print(line.upper(), end='', flush=True)"
TELL: Final = "import os; print(os.environ['AICAN_TEST_KEY'])"


@pytest.fixture
def socket() -> Iterator[Path]:
    with TemporaryDirectory(prefix="aican-") as folder:
        yield Path(folder) / "tools" / "0.sock"


def inside(folder: Path) -> list[str]:
    return [path.name for path in folder.iterdir()]


def python(script: str) -> Launch:
    return sys.executable, ("-c", script)


async def asked(relay: Relay, *sent: bytes) -> bytes:
    incoming, outgoing = os.pipe()
    _ = [os.write(outgoing, each) for each in sent]
    os.close(outgoing)
    answered = io.BytesIO()
    async with relaying((relay,)):
        await through(relay.socket, incoming, answered)
    os.close(incoming)
    return answered.getvalue()


async def test_what_the_agent_asks_is_answered_by_the_program_the_bridge_starts(socket: Path) -> None:
    assert await asked(Relay(socket=socket, launch=python(SHOUT)), b"hello\n", b"again\n") == b"HELLO\nAGAIN\n"


async def test_the_program_has_the_environment_of_the_bridge(socket: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TEST_KEY", "s3")
    assert await asked(Relay(socket=socket, launch=python(TELL))) == b"s3\n"


async def test_a_program_that_ends_first_ends_what_the_agent_started(socket: Path) -> None:
    incoming, outgoing = os.pipe()
    answered = io.BytesIO()
    async with relaying((Relay(socket=socket, launch=python("print('done')")),)):
        await through(socket, incoming, answered)
    os.close(incoming)
    os.close(outgoing)
    assert answered.getvalue() == b"done\n"


async def test_a_program_that_cannot_start_answers_nothing(socket: Path, caplog: pytest.LogCaptureFixture) -> None:
    missing = (str(socket.parent / "missing"), ())
    answered = await asked(Relay(socket=socket, launch=missing))
    assert (answered, [message.partition(":")[0] for message in caplog.messages]) == (
        b"",
        ["a tool cannot be served through the bridge"],
    )


async def test_only_the_user_reaches_the_bridge(socket: Path) -> None:
    async with relaying((Relay(socket=socket, launch=python(SHOUT)),)):
        modes = [stat.S_IMODE(path.stat().st_mode) for path in (socket.parent, socket)]
    assert modes == [0o700, 0o600]


async def test_nothing_is_left_once_the_agent_has_ended(socket: Path) -> None:
    async with relaying((Relay(socket=socket, launch=python(SHOUT)),)):
        there = inside(socket.parent)
    assert (there, inside(socket.parent)) == (["0.sock"], [])


async def test_without_a_tool_to_serve_nothing_is_opened(socket: Path) -> None:
    async with relaying(()):
        assert inside(socket.parent.parent) == []


@dataclass(slots=True)
class Left(ByteSendStream):
    @override
    async def send(self, item: bytes) -> None:
        raise BrokenResourceError(item)

    @override
    async def aclose(self) -> None:
        return None


async def hello() -> AsyncGenerator[bytes]:
    yield b"hello"


async def test_an_agent_that_leaves_before_the_answer_stops_it(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("INFO"):
        await sent_on(hello(), Left())
    assert caplog.messages == ["a tool served through the bridge was left before it had answered"]
