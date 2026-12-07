import re
import subprocess
from typing import TYPE_CHECKING, Final, cast

import anyio
from anyio.streams.buffered import BufferedByteReceiveStream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from anyio.abc import ByteReceiveStream

COMMAND: Final = ("setpriv", "--pdeathsig", "SIGKILL", "--", "pw-metadata", "--monitor", "--name", "default", "0")
DIRECTIONS: Final = {"source": "capture", "sink": "playback"}
_ANNOUNCED: Final = re.compile(r"(?:update|remove): id:0 key:'default\.audio\.(source|sink)'(.*)")
_LONGEST_LINE: Final = 65_536


def announced(line: str) -> tuple[str, str] | None:
    found = _ANNOUNCED.fullmatch(line)
    return None if found is None else (DIRECTIONS[found[1]], found[2])


async def _lines(output: ByteReceiveStream) -> AsyncGenerator[str]:
    buffered = BufferedByteReceiveStream(output)
    while True:
        try:
            line = await buffered.receive_until(b"\n", _LONGEST_LINE)
        except anyio.IncompleteRead:
            return
        yield line.decode()


async def changed_defaults() -> AsyncGenerator[str]:
    known: dict[str, str] = {}
    async with await anyio.open_process(COMMAND, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as monitor:
        async for line in _lines(cast("ByteReceiveStream", monitor.stdout)):
            change = announced(line)
            if change is not None and known.get(change[0]) != change[1]:
                known[change[0]] = change[1]
                yield change[0]
