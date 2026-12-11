from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class Tool:
    alias: str
    command: str | None
    declared: Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Server:
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedByTheBridge:
    variables: tuple[str, ...]


type Access = Server | ServedByTheBridge


@dataclass(frozen=True, slots=True, kw_only=True)
class Presented:
    ways: tuple[str, ...]
    drawing: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Publications:
    programs: Mapping[str, str]
    documents: Mapping[str, tuple[bytes, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreadable:
    reason: str
