import ast
import importlib
import sys
from collections import Counter
from collections.abc import Callable
from importlib.metadata import Distribution, EntryPoint, distributions
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_kernel.discovery import Unfit, Unknown

ROOT: Final = Path(__file__).parents[2]
PACKAGES: Final = ROOT / "packages"
GROUP_PREFIX: Final = "aican."
SPY: Final = """
import importlib
import os
import sys

WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
FORBIDDEN = (
    "socket.",
    "subprocess.",
    "os.system",
    "os.exec",
    "os.fork",
    "os.posix_spawn",
    "os.spawn",
    "os.kill",
    "os.remove",
    "os.rename",
    "os.mkdir",
    "os.rmdir",
    "os.truncate",
    "os.chmod",
    "shutil.",
    "_thread.start",
    "signal.",
    "urllib.",
    "http.client.",
)


def writes(arguments):
    mode = arguments[1] if len(arguments) > 1 else None
    flags = arguments[2] if len(arguments) > 2 else 0
    if isinstance(mode, str):
        return any(letter in mode for letter in "wax+")
    return isinstance(flags, int) and bool(flags & WRITING)


def spy(event, arguments):
    if (event == "open" and writes(arguments)) or event.startswith(FORBIDDEN):
        sys.stderr.write(f"{event} {arguments!r}\\n")


sys.addaudithook(spy)
importlib.import_module(sys.argv[1])
"""


def _group_entries() -> list[tuple[Distribution, EntryPoint]]:
    return sorted(
        (
            (distribution, entry)
            for distribution in distributions()
            for entry in distribution.entry_points
            if entry.group.startswith(GROUP_PREFIX)
        ),
        key=lambda pair: (pair[1].group, pair[1].name, pair[0].name),
    )


def _entries() -> list[EntryPoint]:
    return [entry for _, entry in _group_entries()]


def _entry_ids() -> list[str]:
    return [f"{entry.group}:{entry.name}" for entry in _entries()]


def _port(group: str) -> str:
    plural = group.removeprefix(GROUP_PREFIX)
    return plural.removesuffix("es" if plural.endswith("ches") else "s")


def _found(entry: EntryPoint) -> object:
    discovery = importlib.import_module(f"aican_{_port(entry.group)}.discovery")
    finder = cast("Callable[[str], object]", getattr(discovery, f"{_port(entry.group)}_adapter"))
    return finder(entry.name)


def _repeated() -> list[tuple[str, str]]:
    counted = Counter((entry.group, entry.name) for entry in _entries())
    return sorted(key for key, count in counted.items() if count > 1)


def _conformance(group: str) -> str:
    return f"{_port(group).title().replace('_', '')}Conformance"


def _test_sources(distribution: Distribution) -> list[Path]:
    return sorted((PACKAGES / distribution.name / "tests").rglob("test_*.py"))


def _class_bases(path: Path) -> list[tuple[str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        (ast.unparse(base), ast.unparse(node))
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for base in node.bases
    ]


def _runs_its_conformance(distribution: Distribution, entry: EntryPoint) -> bool:
    return any(
        base == _conformance(entry.group) and entry.attr in body
        for path in _test_sources(distribution)
        for base, body in _class_bases(path)
    )


def _without_conformance() -> list[str]:
    return [
        f"{distribution.name}: {entry.group} {entry.name}"
        for distribution, entry in _group_entries()
        if not _runs_its_conformance(distribution, entry)
    ]


async def _left_in(folder: Path) -> list[anyio.Path]:
    return [path async for path in anyio.Path(folder).iterdir()]


def test_the_rules_find_the_registered_adapters() -> None:
    assert "loopback" in {entry.name for entry in _entries()}


def test_an_adapter_name_is_registered_once_in_its_group() -> None:
    assert _repeated() == []


@pytest.mark.parametrize("entry", _entries(), ids=_entry_ids())
def test_a_registered_adapter_builds_the_adapter_of_its_port(entry: EntryPoint) -> None:
    assert not isinstance(_found(entry), Unknown | Unfit)


@pytest.mark.anyio
@pytest.mark.parametrize("entry", _entries(), ids=_entry_ids())
async def test_importing_a_registered_adapter_writes_connects_starts_and_prints_nothing(
    entry: EntryPoint, tmp_path: Path
) -> None:
    imported = await anyio.run_process(
        [sys.executable, "-I", "-B", "-c", SPY, entry.module], cwd=tmp_path, env={"HOME": str(tmp_path)}
    )
    assert (imported.stdout, imported.stderr, await _left_in(tmp_path)) == (b"", b"", [])


def test_every_registered_adapter_runs_the_conformance_suite_of_its_port() -> None:
    assert _without_conformance() == []
