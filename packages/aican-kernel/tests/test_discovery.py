import math
from collections import OrderedDict
from collections.abc import Mapping, MutableMapping
from importlib.metadata import EntryPoint, EntryPoints, version

from aican_kernel.discovery import Unfit, Unknown, deferred, found, version_of

GROUP = "aican.examples"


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
