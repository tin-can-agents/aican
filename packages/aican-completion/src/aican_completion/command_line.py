import shutil
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Final

from aican_completion.domain.walk import Candidate, Entry, over, question, started, taken

type Ask = Callable[[tuple[str, ...]], Awaitable[Sequence[Candidate] | None]]

WHOLE: Final = -1


def executable(command: str) -> Path | None:
    found = shutil.which(command)
    return None if found is None else Path(found).resolve()


def located(command: str | None, size: int) -> tuple[Path, bytes] | str:
    if command is None:
        return "no command declared"
    path = executable(command)
    if path is None:
        return "command not found"
    try:
        with path.open("rb") as file:
            return path, file.read(size)
    except OSError:
        return "command unreadable"


async def walk(ask: Ask, *, depth: int, largest: int) -> tuple[Entry, ...] | None:
    top = await ask(())
    if top is None:
        return None
    walking = started(top)
    while not over(walking, largest):
        asked = question(walking, depth)
        below = () if asked is None else await ask(asked) or ()
        walking = taken(walking, below)
    return walking.entries
