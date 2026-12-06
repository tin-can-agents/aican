import secrets
import subprocess
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Final, cast

import anyio

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from pathlib import Path

    from anyio.abc import ByteReceiveStream, Process

PATIENCE: Final = 10.0


def configuration(directory: Path, address: str) -> Path:
    path = directory / "bus.conf"
    parts = (
        f"<busconfig><type>session</type><listen>{address}</listen><auth>EXTERNAL</auth>",
        "<policy context='default'><allow send_destination='*'/><allow receive_sender='*'/><allow own='*'/>",
        "</policy></busconfig>",
    )
    _ = path.write_text("".join(parts), encoding="utf-8")
    return path


@asynccontextmanager
async def running_bus(directory: Path) -> AsyncGenerator[tuple[str, Process]]:
    address = f"unix:abstract=aican-test-{secrets.token_hex(8)}"
    command = ["dbus-daemon", "--nofork", f"--config-file={configuration(directory, address)}", "--print-address"]
    async with await anyio.open_process(command, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as daemon:
        stdout = cast("ByteReceiveStream", daemon.stdout)
        with anyio.fail_after(PATIENCE):
            printed = await stdout.receive()
        yield printed.decode().strip(), daemon
        if daemon.returncode is None:
            daemon.terminate()
