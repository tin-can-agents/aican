import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from aican.features.control.domain.documents import Publications, Unreadable

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aican.features.control.abilities.authorize_tools.domain.authorization import Fingerprint
    from aican.features.control.abilities.authorize_tools.domain.ports import Publisher
    from aican.features.control.domain.tool import Tool


def _hashed(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def _digest(command: str) -> str | None:
    found = shutil.which(command)
    if found is None:
        return None
    with Path(found).resolve().open("rb") as file:
        return f"sha256:{hashlib.file_digest(file, 'sha256').hexdigest()}"


def _programs(tool: Tool, published: Iterable[Publications]) -> dict[str, str | None]:
    own = {} if tool.command is None else {"command": tool.command}
    programs = own | {name: command for each in published for name, command in each.programs.items()}
    return {name: _digest(command) for name, command in programs.items()}


def _documents(published: Iterable[Publications]) -> dict[str, str | None]:
    return {
        name: ",".join(map(_hashed, contents)) or None
        for each in published
        for name, contents in each.documents.items()
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class ProgramFiles:
    publishers: tuple[Publisher, ...]

    async def fingerprint(self, tool: Tool, /) -> Fingerprint | Unreadable:
        answers = [await publisher.publications(tool) for publisher in self.publishers]
        unread = next((each for each in answers if isinstance(each, Unreadable)), None)
        if unread is not None:
            return unread
        published = [each for each in answers if isinstance(each, Publications)]
        digests = _programs(tool, published) | _documents(published)
        return ";".join(f"{name}={digest}" for name, digest in digests.items() if digest is not None) or None
