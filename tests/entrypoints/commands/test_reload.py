import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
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
_ = signal.signal(signal.SIGHUP, lambda _number, _frame: None)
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
