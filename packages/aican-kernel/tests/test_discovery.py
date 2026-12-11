import math
import sys
from collections import OrderedDict
from collections.abc import Mapping, MutableMapping
from importlib.metadata import EntryPoint, EntryPoints, version
from typing import TYPE_CHECKING, Final

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_kernel.commands import Arguments, Command, Done, Failed
from aican_kernel.discovery import (
    Unfit,
    Unknown,
    command_of,
    deferred,
    found,
    installed_entry_points,
    launch_of,
    registered_commands,
    registered_launches,
    version_of,
)
from aican_kernel.launches import Launch, no_variables

if TYPE_CHECKING:
    from pathlib import Path

GROUP = "aican.examples"
INSTALLED_LATE: Final = """
import sys
from pathlib import Path

from aican_kernel.discovery import installed_entry_points

site = Path(sys.argv[1])
_ = installed_entry_points()
distribution = site / "late-0.dist-info"
distribution.mkdir(parents=True)
_ = (distribution / "METADATA").write_text("Metadata-Version: 2.1\\nName: late\\nVersion: 0\\n", encoding="utf-8")
entries = "[aican.examples]\\nlate = collections:OrderedDict\\n"
_ = (distribution / "entry_points.txt").write_text(entries, encoding="utf-8")
if sys.argv[2] == "forgotten":
    installed_entry_points.cache_clear()
_ = sys.stdout.write(" ".join(sorted(installed_entry_points().select(group="aican.examples").names)))
"""


def entries(**values: str) -> EntryPoints:
    return EntryPoints(EntryPoint(name=name, value=value, group=GROUP) for name, value in values.items())


def test_an_adapter_is_found_by_the_name_written_in_the_settings() -> None:
    assert isinstance(found(entries(ordered="collections:OrderedDict"), "ordered", MutableMapping), OrderedDict)


def test_a_name_no_package_registers_is_unknown_and_the_registered_names_are_given() -> None:
    assert found(entries(ordered="collections:OrderedDict", plain="builtins:dict"), "sorted", Mapping) == Unknown(
        name="sorted", known=("ordered", "plain")
    )


def test_a_registered_object_that_does_not_build_the_port_is_unfit() -> None:
    assert found(entries(queue="collections:deque"), "queue", Mapping) == Unfit(name="queue", value="collections:deque")


def test_a_registered_object_that_builds_nothing_is_unfit() -> None:
    assert found(entries(pi="math:pi"), "pi", Mapping) == Unfit(name="pi", value="math:pi")


def test_what_a_reference_names_is_imported_only_when_asked_for() -> None:
    assert deferred("math:floor") is math.floor


def test_the_version_of_an_installed_distribution_is_read_from_its_metadata() -> None:
    assert version_of("aican-kernel") == version("aican-kernel")


async def nothing(_sections: Mapping[str, Section], _arguments: Arguments, /) -> Done | Failed:
    return Done(lines=())


QUIET = Command(name="check", help="Check nothing.", parameters=(), run=nothing)


def test_a_registered_command_is_taken_as_declared() -> None:
    assert command_of("example.quiet.check", "example:QUIET", QUIET) is QUIET


def test_a_registered_object_that_is_not_a_command_is_unfit() -> None:
    assert command_of("example.pi.check", "math:pi", math.pi) == Unfit(name="example.pi.check", value="math:pi")


def test_every_registered_command_is_a_command() -> None:
    assert [name for name, command in registered_commands() if isinstance(command, Unfit)] == []


WRAPPED = Launch(prefix=("wrapper",), variables=no_variables)


def test_a_registered_launch_is_taken_as_declared() -> None:
    assert launch_of("example.wrapped", "example:WRAPPED", WRAPPED) is WRAPPED


def test_a_registered_object_that_is_not_a_launch_is_unfit() -> None:
    assert launch_of("example.pi", "math:pi", math.pi) == Unfit(name="example.pi", value="math:pi")


def test_every_registered_launch_is_a_launch() -> None:
    assert [name for name, launch in registered_launches() if isinstance(launch, Unfit)] == []


def test_the_installed_entry_points_are_read_once() -> None:
    assert installed_entry_points() is installed_entry_points()


async def names_after_a_late_install(tmp_path: Path, read: str) -> str:
    site = tmp_path / "site"
    ran = await anyio.run_process(
        [sys.executable, "-B", "-c", INSTALLED_LATE, str(site), read],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PYTHONPATH": str(site)},
    )
    return ran.stdout.decode()


@pytest.mark.anyio
async def test_a_package_installed_after_the_entry_points_were_read_is_not_seen_while_they_are_kept(
    tmp_path: Path,
) -> None:
    assert await names_after_a_late_install(tmp_path, "kept") == ""


@pytest.mark.anyio
async def test_a_package_installed_after_the_entry_points_were_read_is_seen_once_they_are_forgotten(
    tmp_path: Path,
) -> None:
    assert await names_after_a_late_install(tmp_path, "forgotten") == "late"
