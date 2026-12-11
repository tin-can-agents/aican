import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from aican.features.control.abilities.authorize_tools.implementation.program_files import ProgramFiles
from aican.features.control.domain.documents import Publications, Unreadable
from aican.features.control.domain.tool import Tool

pytestmark = pytest.mark.anyio


@dataclass(frozen=True, slots=True)
class Published:
    programs: Mapping[str, str] = field(default_factory=dict[str, str])
    documents: Mapping[str, tuple[bytes, ...]] = field(default_factory=dict[str, tuple[bytes, ...]])

    async def publications(self, _tool: Tool, /) -> Publications | Unreadable:
        return Publications(programs=self.programs, documents=self.documents)


@dataclass(frozen=True, slots=True)
class Unread:
    reason: str

    async def publications(self, _tool: Tool, /) -> Publications | Unreadable:
        return Unreadable(reason=self.reason)


def tool(command: str | None) -> Tool:
    return Tool(
        alias="chrono", command=command, declared={}, ways=(), drawing=None, server=None, served=False, variables=()
    )


async def fingerprint(command: str | None, *publishers: Published | Unread) -> str | Unreadable | None:
    return await ProgramFiles(publishers=publishers).fingerprint(tool(command))


def program(directory: Path, name: str, content: bytes) -> Path:
    path = directory / name
    _ = path.write_bytes(content)
    path.chmod(0o755)
    return path


def digest(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def on_path(monkeypatch: pytest.MonkeyPatch, directory: Path) -> None:
    monkeypatch.setenv("PATH", str(directory))


async def test_a_command_is_known_by_the_digest_of_its_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ = program(tmp_path, "chrono", b"one")
    on_path(monkeypatch, tmp_path)
    assert await fingerprint("chrono") == f"command={digest(b'one')}"


async def test_a_link_is_followed_to_the_file_it_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = program(tmp_path, "chrono-1.2", b"one")
    (tmp_path / "chrono").symlink_to(target)
    on_path(monkeypatch, tmp_path)
    assert await fingerprint("chrono") == f"command={digest(b'one')}"


async def test_a_published_program_is_known_by_the_digest_of_its_file(tmp_path: Path) -> None:
    server = program(tmp_path, "serve", b"two")
    assert await fingerprint(None, Published({"mcp": str(server)})) == f"mcp={digest(b'two')}"


async def test_a_tool_is_known_by_all_its_programs_then_its_documents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = program(tmp_path, "chrono", b"one")
    on_path(monkeypatch, tmp_path)
    first = Published({"mcp": "chrono"}, {"early": (b"two",)})
    last = Published({"launch": "chrono"}, {"description": (b"three", b"four"), "desktop": ()})
    assert await fingerprint("chrono", first, last) == ";".join(
        (
            f"command={digest(b'one')}",
            f"mcp={digest(b'one')}",
            f"launch={digest(b'one')}",
            f"early={digest(b'two')}",
            f"description={digest(b'three')},{digest(b'four')}",
        )
    )


async def test_a_program_not_found_has_no_fingerprint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    on_path(monkeypatch, tmp_path)
    assert await fingerprint("chrono", Published({"mcp": "chrono"})) is None


async def test_a_tool_that_publishes_nothing_has_no_fingerprint() -> None:
    assert await fingerprint(None, Published()) is None


async def test_a_document_that_cannot_be_read_makes_the_fingerprint_unreadable() -> None:
    publishers = (Published({}, {"description": (b"one",)}), Unread("spec.xml: connection refused"))
    assert await fingerprint(None, *publishers) == Unreadable(reason="spec.xml: connection refused")
