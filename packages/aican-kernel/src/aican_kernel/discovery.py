from dataclasses import dataclass
from functools import cache
from importlib.metadata import entry_points, version
from pkgutil import resolve_name
from typing import TYPE_CHECKING, Final, cast

from aican_kernel.commands import Command
from aican_kernel.launches import Launch

if TYPE_CHECKING:
    from importlib.metadata import EntryPoint, EntryPoints

COMMANDS: Final = "aican.commands"
LAUNCHES: Final = "aican.launches"


@dataclass(frozen=True, slots=True, kw_only=True)
class Unknown:
    name: str
    known: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unfit:
    name: str
    value: str


@cache
def installed_entry_points() -> EntryPoints:
    return entry_points()


def version_of(distribution: str, /) -> str:
    return version(distribution)


def found[P](entries: EntryPoints, name: str, port: type[P], /) -> P | Unknown | Unfit:
    if name not in entries.names:
        return Unknown(name=name, known=tuple(sorted(entries.names)))
    entry = entries[name]
    factory = cast("object", entry.load())
    built: object = factory() if callable(factory) else None
    return built if isinstance(built, port) else Unfit(name=name, value=entry.value)


def deferred(reference: str, /) -> object:
    return cast("object", resolve_name(reference))


def command_of(name: str, value: str, loaded: object, /) -> Command | Unfit:
    return loaded if isinstance(loaded, Command) else Unfit(name=name, value=value)


def launch_of(name: str, value: str, loaded: object, /) -> Launch | Unfit:
    return loaded if isinstance(loaded, Launch) else Unfit(name=name, value=value)


def _registered(group: str) -> tuple[tuple[EntryPoint, object], ...]:
    return tuple(
        (entry, cast("object", entry.load()))
        for entry in sorted(installed_entry_points().select(group=group), key=lambda entry: entry.name)
    )


def registered_commands() -> tuple[tuple[str, Command | Unfit], ...]:
    return tuple((entry.name, command_of(entry.name, entry.value, loaded)) for entry, loaded in _registered(COMMANDS))


def registered_launches() -> tuple[tuple[str, Launch | Unfit], ...]:
    return tuple((entry.name, launch_of(entry.name, entry.value, loaded)) for entry, loaded in _registered(LAUNCHES))
