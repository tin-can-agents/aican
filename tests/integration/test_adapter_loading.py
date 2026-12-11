import importlib
import sys
import tomllib
from collections.abc import Callable
from importlib.metadata import EntryPoint, distributions
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_kernel.discovery import Unfit, Unknown

GROUP_PREFIX: Final = "aican."
COMMANDS: Final = "aican.commands"
LAUNCHES: Final = "aican.launches"
type Table = dict[str, object]

PACKAGES: Final = Path(__file__).parents[2] / "packages"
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
sys.stdout.write(" ".join(sorted(sys.modules.keys() & set(sys.argv[2:]))))
"""


def _engines_of(project: Path) -> list[str]:
    tool = cast("Table", tomllib.loads(project.read_text(encoding="utf-8")).get("tool", {}))
    tests = cast("Table", cast("Table", tool.get("aican", {})).get("tests", {}))
    return cast("list[str]", tests.get("engines", []))


ENGINES: Final = sorted({engine for path in PACKAGES.glob("*/pyproject.toml") for engine in _engines_of(path)})


def _entries() -> list[EntryPoint]:
    return sorted(
        (
            entry
            for distribution in distributions()
            for entry in distribution.entry_points
            if entry.group.startswith(GROUP_PREFIX)
        ),
        key=lambda entry: (entry.group, entry.name),
    )


def _adapter_entries() -> list[EntryPoint]:
    return [entry for entry in _entries() if entry.group not in {COMMANDS, LAUNCHES}]


def _entry_ids(entries: list[EntryPoint]) -> list[str]:
    return [f"{entry.group}:{entry.name}" for entry in entries]


def _port(group: str) -> str:
    plural = group.removeprefix(GROUP_PREFIX)
    return plural.removesuffix("es" if plural.endswith("ches") else "s")


def _found(entry: EntryPoint) -> object:
    discovery = importlib.import_module(f"aican_{_port(entry.group)}.discovery")
    finder = cast("Callable[[str], object]", getattr(discovery, f"{_port(entry.group)}_adapter"))
    return finder(entry.name)


async def _left_in(folder: Path) -> list[anyio.Path]:
    return [path async for path in anyio.Path(folder).iterdir()]


def test_the_registered_adapters_are_found() -> None:
    assert {"loopback", "fake"} <= {entry.name for entry in _entries()}


def test_the_engines_the_packages_declare_are_found() -> None:
    assert ENGINES


@pytest.mark.parametrize("entry", _adapter_entries(), ids=_entry_ids(_adapter_entries()))
def test_a_registered_adapter_builds_the_adapter_of_its_port(entry: EntryPoint) -> None:
    assert not isinstance(_found(entry), Unknown | Unfit)


@pytest.mark.integration
@pytest.mark.anyio
@pytest.mark.parametrize("entry", _entries(), ids=_entry_ids(_entries()))
async def test_importing_what_is_registered_loads_no_engine_and_writes_connects_starts_and_prints_nothing(
    entry: EntryPoint, tmp_path: Path
) -> None:
    imported = await anyio.run_process(
        [sys.executable, "-I", "-B", "-c", SPY, entry.module, *ENGINES], cwd=tmp_path, env={"HOME": str(tmp_path)}
    )
    assert (imported.stdout, imported.stderr, await _left_in(tmp_path)) == (b"", b"", [])
