import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import anyio
from aican_tool_launch.ports import Failed, Launch, Outcome, Started, ToolLaunch

from aican_tool_launch_setsid.domain.program import program_of, setsid_argv

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class SetsidLaunch(ToolLaunch):
    timeout: float
    program: str

    async def _run(self, argv: tuple[str, ...], environment: Mapping[str, str]) -> Outcome:
        try:
            process = await anyio.open_process(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={**os.environ, **environment},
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
        return Started()

    @override
    async def launch(self, launch: Launch, /) -> Outcome:
        argv = program_of(launch.action)
        if not argv:
            return Failed(reason="this command launches no program")
        if shutil.which(argv[0]) is None:
            return Failed(reason=f"{argv[0]} is not installed")
        return await self._run(setsid_argv(self.program, argv, launch.targets), launch.environment)
