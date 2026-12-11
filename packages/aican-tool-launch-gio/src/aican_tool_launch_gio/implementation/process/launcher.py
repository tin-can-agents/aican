import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import anyio
from aican_tool_launch.ports import Failed, Launch, Outcome, Started, ToolLaunch

from aican_tool_launch_gio.domain.entry import NotAnEntry, entry_of, gio_argv

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class GioLaunch(ToolLaunch):
    timeout: float
    program: str

    async def _run(self, argv: tuple[str, ...], environment: Mapping[str, str]) -> Outcome:
        with tempfile.TemporaryFile() as errors:
            try:
                process = await anyio.open_process(
                    argv,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=errors,
                    start_new_session=True,
                    env={**os.environ, **environment},
                )
            except OSError as error:
                return Failed(reason=f"gio cannot be run: {error}")
            async with process:
                with anyio.move_on_after(self.timeout):
                    _ = await process.wait()
                if process.returncode is None:
                    process.kill()
                    return Failed(reason="gio did not answer in time")
            if process.returncode != 0:
                _ = errors.seek(0)
                said = errors.read().decode(errors="replace").strip()
                return Failed(reason=said or f"gio launch ended with code {process.returncode}")
        return Started()

    @override
    async def launch(self, launch: Launch, /) -> Outcome:
        entry = entry_of(launch.action)
        if isinstance(entry, NotAnEntry):
            return Failed(reason="this command launches no desktop entry")
        return await self._run(gio_argv(self.program, entry.path, launch.targets), launch.environment)
