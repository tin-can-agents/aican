import contextlib
import os
import signal
import subprocess
import tempfile
from typing import TYPE_CHECKING, Final, Protocol, cast

import anyio

from aican_completion.domain.environment import neutral

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from anyio.abc import ByteReceiveStream

LARGEST_ANSWER: Final = 1 << 20


class Run(Protocol):
    async def __call__(self, argv: Sequence[str], /, *, environment: Mapping[str, str]) -> str | None: ...


def neutral_environment() -> dict[str, str]:
    return neutral(os.environ)


async def _read(stream: ByteReceiveStream) -> bytes | None:
    answer = bytearray()
    async for chunk in stream:
        answer += chunk
        if len(answer) > LARGEST_ANSWER:
            return None
    return bytes(answer)


def _kill_group(pid: int) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


async def probe(argv: Sequence[str], /, *, environment: Mapping[str, str]) -> str | None:
    with tempfile.TemporaryDirectory(prefix="aican-probe-") as empty:
        try:
            process = await anyio.open_process(
                list(argv),
                stdin=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=empty,
                env={**neutral_environment(), **environment},
                start_new_session=True,
            )
        except OSError:
            return None
        async with process:
            try:
                answer = await _read(cast("ByteReceiveStream", process.stdout))
                if answer is None:
                    _kill_group(process.pid)
                    return None
                returncode = await process.wait()
            except anyio.get_cancelled_exc_class():
                _kill_group(process.pid)
                raise
    return answer.decode(errors="replace") if returncode == 0 else None
