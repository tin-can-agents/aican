import fcntl
import json
import os
import tempfile
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import dropwhile
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast
from urllib.parse import quote, unquote

import anyio

from aican.features.history.abilities.keep_history.domain.message import AT, DIRECTORY
from aican.features.history.abilities.keep_history.domain.ports import Conversation

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator, Mapping

SUFFIX: Final = ".jsonl"
DRAFT: Final = ".draft"
PRIVATE_DIRECTORY: Final = 0o700
PRIVATE_FILE: Final = 0o600


@contextmanager
def _locked(directory: Path) -> Generator[None]:
    directory.mkdir(mode=PRIVATE_DIRECTORY, parents=True, exist_ok=True)
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _kept_in(directory: Path) -> list[Path]:
    return sorted(directory.glob(f"*{SUFFIX}"))


def _drafts_in(directory: Path) -> list[Path]:
    return sorted(directory.glob(f"*{DRAFT}"))


def _moment(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)


def _stamp(line: bytes, key: str) -> str | None:
    try:
        message = cast("Mapping[str, Mapping[str, Mapping[str, object]]]", json.loads(line))
        stamped = message["params"]["_meta"][key]
    except KeyError, TypeError, ValueError:
        return None
    return stamped if isinstance(stamped, str) else None


def _told_at(line: bytes) -> datetime | None:
    try:
        return datetime.fromisoformat(_stamp(line, AT) or "")
    except ValueError:
        return None


def _conversation(path: Path) -> Conversation:
    with path.open("rb") as lines:
        last = b"".join(deque(lines, maxlen=1))
    name = unquote(path.name.removesuffix(SUFFIX))
    return Conversation(name=name, directory=_stamp(last, DIRECTORY), updated_at=_moment(path))


def _expired(line: bytes, before: datetime) -> bool:
    at = _told_at(line)
    return at is None or at < before


def _rewritten(path: Path, before: datetime) -> None:
    times = path.stat()
    descriptor, draft = tempfile.mkstemp(dir=path.parent, suffix=DRAFT)
    with os.fdopen(descriptor, "wb") as kept, path.open("rb") as lines:
        recent: Iterator[bytes] = dropwhile(lambda line: _expired(line, before), lines)
        kept.writelines(recent)
    os.utime(draft, ns=(times.st_atime_ns, times.st_mtime_ns))
    _ = Path(draft).replace(path)


def _starts_before(path: Path, before: datetime) -> bool:
    with path.open("rb") as lines:
        return _expired(lines.readline(), before)


@dataclass(frozen=True, slots=True)
class HistoryFiles:
    directory: Path

    def _path(self, conversation: str) -> Path:
        return self.directory / f"{quote(conversation, safe='', errors='replace')}{SUFFIX}"

    async def keep(self, conversation: str, line: str, /) -> None:
        await anyio.to_thread.run_sync(self._append, conversation, line)

    def _append(self, conversation: str, line: str) -> None:
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
        with _locked(self.directory):
            descriptor = os.open(self._path(conversation), flags, PRIVATE_FILE)
            with os.fdopen(descriptor, "ab") as file:
                _ = file.write(f"{line}\n".encode())

    async def purge(self, before: datetime, /) -> None:
        await anyio.to_thread.run_sync(self._purge, before)

    def _purge(self, before: datetime) -> None:
        if not self.directory.exists():
            return
        with _locked(self.directory):
            self.directory.chmod(PRIVATE_DIRECTORY)
            for draft in _drafts_in(self.directory):
                draft.unlink()
            for path in _kept_in(self.directory):
                if _moment(path) < before:
                    path.unlink()
                elif _starts_before(path, before):
                    _rewritten(path, before)

    async def conversations(self) -> tuple[Conversation, ...]:
        return await anyio.to_thread.run_sync(self._conversations)

    def _conversations(self) -> tuple[Conversation, ...]:
        with _locked(self.directory):
            found = [_conversation(path) for path in _kept_in(self.directory)]
        return tuple(sorted(found, key=lambda conversation: conversation.updated_at))

    async def read(self, conversation: str, /) -> tuple[str, ...]:
        return await anyio.to_thread.run_sync(self._read, conversation)

    def _read(self, conversation: str) -> tuple[str, ...]:
        path = self._path(conversation)
        return tuple(path.read_text(encoding="utf-8").removesuffix("\n").split("\n")) if path.exists() else ()


@dataclass(frozen=True, slots=True)
class HistoryOff:
    files: HistoryFiles

    async def keep(self, _conversation: str, _line: str, /) -> None:
        return None

    async def purge(self, before: datetime, /) -> None:
        await self.files.purge(before)

    async def conversations(self) -> tuple[Conversation, ...]:
        return ()

    async def read(self, _conversation: str, /) -> tuple[str, ...]:
        return ()


def cleared(directory: Path) -> int:
    if not directory.exists():
        return 0
    with _locked(directory):
        kept = _kept_in(directory)
        for path in (*kept, *_drafts_in(directory)):
            path.unlink()
    return len(kept)
