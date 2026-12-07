from dataclasses import dataclass
from importlib.metadata import version
from pkgutil import resolve_name
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from importlib.metadata import EntryPoints


@dataclass(frozen=True, slots=True, kw_only=True)
class Unknown:
    name: str
    known: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unfit:
    name: str
    value: str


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
