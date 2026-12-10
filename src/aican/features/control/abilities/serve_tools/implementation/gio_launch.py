import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

from aican.features.control.domain.ports import Done, Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.domain.calls import Launch

GIO: Final = "gio"


def gio_argv(program: str, launch: Launch) -> list[str]:
    return [program, "launch", launch.action.entry, *launch.targets]


@dataclass(frozen=True, slots=True, kw_only=True)
class GioLaunch:
    timeout: float
    environment: Mapping[str, str]
    program: str = GIO

    async def launch(self, launch: Launch, /) -> Outcome:
        with tempfile.TemporaryFile() as errors:
            try:
                process = await anyio.open_process(
                    gio_argv(self.program, launch),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=errors,
                    start_new_session=True,
                    env={**os.environ, **self.environment},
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
        return Done(value=None)
