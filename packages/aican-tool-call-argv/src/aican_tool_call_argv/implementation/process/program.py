import os
import signal
import subprocess
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

import anyio
from aican_tool_call.ports import Call, Failed, Outcome, ToolCalls

from aican_tool_call_argv.domain.program import outcome_of, program_of

if TYPE_CHECKING:
    from typing import IO

    from anyio.abc import Process

LONGEST_TAIL: Final = 4096


def _tail(file: IO[bytes]) -> str:
    size = file.seek(0, os.SEEK_END)
    _ = file.seek(max(0, size - LONGEST_TAIL))
    return file.read().decode(errors="replace")


async def _killed(process: Process) -> None:
    with anyio.CancelScope(shield=True), suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
        _ = await process.wait()


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramCalls(ToolCalls):
    timeout: float

    async def _ended(self, process: Process) -> int | None:
        try:
            with anyio.move_on_after(self.timeout):
                return await process.wait()
        finally:
            if process.returncode is None:
                await _killed(process)
        return None

    async def _run(self, argv: tuple[str, ...]) -> Outcome:
        with tempfile.TemporaryFile() as errors:
            try:
                process = await anyio.open_process(
                    argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors, start_new_session=True
                )
            except OSError as error:
                return Failed(reason=f"{argv[0]} cannot be run: {error.strerror}")
            code = await self._ended(process)
            if code is None:
                return Failed(reason=f"{argv[0]} did not end within {self.timeout} s")
            return outcome_of(argv[0], code, _tail(errors))

    @override
    async def call(self, call: Call, /) -> Outcome:
        argv = program_of(call)
        return argv if isinstance(argv, Failed) else await self._run(argv)
