import fcntl
import sys
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Final

import anyio
import pytest
from anyio.abc import Process
from click.testing import CliRunner, Result

from aican.entrypoints.commands.reload import reload

BRIDGE: Final = """
import signal
import sys
from pathlib import Path

from aican.libraries.pid_file.pid_file import written

_ = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGHUP})
with written(Path(sys.argv[1])):
    print("ready", flush=True)
    print(signal.Signals(signal.sigwait({signal.SIGHUP})).name, flush=True)
"""
PATIENCE: Final = 10.0


def pid_file(runtime: Path) -> Path:
    return runtime / "aican" / "bridge.pid"


def reloaded(runtime: Path) -> Result:
    return CliRunner().invoke(reload, [], env={"XDG_RUNTIME_DIR": str(runtime)})


@asynccontextmanager
async def running_bridge(path: Path) -> AsyncGenerator[Process]:
    async with await anyio.open_process([sys.executable, "-c", BRIDGE, str(path)]) as bridge:
        assert await told(bridge) == "ready\n"
        yield bridge
        bridge.kill()


async def told(bridge: Process) -> str:
    assert bridge.stdout is not None
    with anyio.fail_after(PATIENCE):
        return (await bridge.stdout.receive()).decode()


@pytest.mark.anyio
async def test_the_running_bridge_is_sent_a_hangup(tmp_path: Path) -> None:
    async with running_bridge(pid_file(tmp_path)) as bridge:
        _ = reloaded(tmp_path)
        assert await told(bridge) == "SIGHUP\n"


@pytest.mark.anyio
async def test_the_bridge_reached_is_named(tmp_path: Path) -> None:
    async with running_bridge(pid_file(tmp_path)) as bridge:
        assert f"process {bridge.pid}" in reloaded(tmp_path).output


def test_no_bridge_is_reached_without_a_pid_file(tmp_path: Path) -> None:
    result = reloaded(tmp_path)
    assert (result.exit_code, f"no bridge runs: no PID file at {pid_file(tmp_path)}" in result.output) == (1, True)


def test_no_bridge_is_reached_through_a_pid_file_left_by_one_that_ended(tmp_path: Path) -> None:
    path = pid_file(tmp_path)
    path.parent.mkdir()
    _ = path.write_text("4242\n", encoding="utf-8")
    result = reloaded(tmp_path)
    assert (result.exit_code, "left by a bridge that has ended" in result.output) == (1, True)


@contextmanager
def locked(path: Path) -> Generator[None]:
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def test_a_bridge_still_starting_is_asked_to_be_waited_for(tmp_path: Path) -> None:
    path = pid_file(tmp_path)
    path.parent.mkdir()
    with locked(path):
        result = reloaded(tmp_path)
    assert (result.exit_code, "still starting" in result.output) == (1, True)
