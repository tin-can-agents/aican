from dataclasses import dataclass
from functools import cache
from importlib.metadata import entry_points, version
from pkgutil import resolve_name
from typing import TYPE_CHECKING, Final, cast

from aican_kernel.commands import Command

if TYPE_CHECKING:
    from importlib.metadata import EntryPoints

COMMANDS: Final = "aican.commands"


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


def registered_commands() -> tuple[tuple[str, Command | Unfit], ...]:
    return tuple(
        (entry.name, command_of(entry.name, entry.value, cast("object", entry.load())))
        for entry in sorted(installed_entry_points().select(group=COMMANDS), key=lambda entry: entry.name)
    )
