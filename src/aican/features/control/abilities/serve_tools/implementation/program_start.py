import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

from aican.features.control.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.domain.calls import Start

SETSID: Final = "setsid"


def setsid_argv(program: str, start: Start) -> list[str]:
    return [program, "--fork", *start.action.argv, *start.targets]


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramStart:
    timeout: float
    environment: Mapping[str, str]
    program: str = SETSID

    async def start(self, start: Start, /) -> Outcome:
        launched = start.action.argv[0]
        if shutil.which(launched) is None:
            return Failed(reason=f"{launched} is not installed")
        try:
            process = await anyio.open_process(
                setsid_argv(self.program, start),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={**os.environ, **self.environment},
            )
        except OSError as error:
            return Failed(reason=f"setsid cannot be run: {error}")
        async with process:
            with anyio.move_on_after(self.timeout):
                _ = await process.wait()
            if process.returncode is None:
                process.kill()
                return Failed(reason="setsid did not answer in time")
        if process.returncode != 0:
            return Failed(reason=f"setsid ended with code {process.returncode}")
        return Done(value=None)
