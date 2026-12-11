import signal
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

import anyio
import click
import pytest
from anyio.abc import Process
from click.testing import CliRunner

from aican.entrypoints.commands.session import START, STOP, start, stop

pytestmark = pytest.mark.anyio

BRIDGE: Final = """
import signal
import sys
from pathlib import Path

from aican.libraries.pid_file.pid_file import written

ORDERS = {signal.SIGUSR1, signal.SIGUSR2}
_ = signal.pthread_sigmask(signal.SIG_BLOCK, ORDERS)
for order in ORDERS:
    _ = signal.signal(order, lambda _number, _frame: None)
with written(Path(sys.argv[1])):
    print("ready", flush=True)
    print(signal.Signals(signal.sigwait(ORDERS)).name, flush=True)
"""
OLDER_BRIDGE: Final = """
import signal
import sys
from pathlib import Path

from aican.libraries.pid_file.pid_file import written

with written(Path(sys.argv[1])):
    print("ready", flush=True)
    _ = signal.pause()
"""
PATIENCE: Final = 10.0


@asynccontextmanager
async def running_bridge(path: Path, code: str = BRIDGE) -> AsyncGenerator[Process]:
    async with await anyio.open_process([sys.executable, "-c", code, str(path)]) as bridge:
        assert await told(bridge) == "ready\n"
        yield bridge
        bridge.kill()


async def told(bridge: Process) -> str:
    assert bridge.stdout is not None
    with anyio.fail_after(PATIENCE):
        return (await bridge.stdout.receive()).decode()


@pytest.mark.parametrize(("command", "number"), [(start, START), (stop, STOP)])
async def test_the_running_bridge_is_sent_the_order(
    tmp_path: Path, command: click.Command, number: signal.Signals
) -> None:
    async with running_bridge(tmp_path / "aican" / "bridge.pid") as bridge:
        _ = CliRunner().invoke(command, [], env={"XDG_RUNTIME_DIR": str(tmp_path)})
        assert await told(bridge) == f"{number.name}\n"


@pytest.mark.parametrize("command", [start, stop])
async def test_a_bridge_too_old_to_take_the_order_is_left_alone(tmp_path: Path, command: click.Command) -> None:
    async with running_bridge(tmp_path / "aican" / "bridge.pid", OLDER_BRIDGE) as bridge:
        result = CliRunner().invoke(command, [], env={"XDG_RUNTIME_DIR": str(tmp_path)})
        assert (result.exit_code, f"process {bridge.pid}, does not take this order" in result.output) == (1, True)
