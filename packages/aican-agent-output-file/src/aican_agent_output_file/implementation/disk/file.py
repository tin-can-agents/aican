import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio

if TYPE_CHECKING:
    from pathlib import Path

    from aican_agent_output.ports import Feed

PRIVATE: Final = 0o600


def _append(path: Path, line: str) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, PRIVATE)
    with os.fdopen(descriptor, "ab") as file:
        _ = file.write(f"{line}\n".encode())


@dataclass(frozen=True, slots=True)
class AppendedFile:
    path: Path

    async def follow(self, feed: Feed, /) -> None:
        async with feed.live() as lines:
            async for line in lines:
                await anyio.to_thread.run_sync(_append, self.path, line)
