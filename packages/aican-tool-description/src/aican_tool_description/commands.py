from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

type Json = bool | int | float | str | Sequence[Json] | Mapping[str, Json] | None

NO_PARAMETERS: Final[Mapping[str, Json]] = {"type": "object", "properties": {}, "additionalProperties": False}


@dataclass(frozen=True, slots=True, kw_only=True)
class Hints:
    read_only: bool | None
    destructive: bool | None
    idempotent: bool | None
    open_world: bool | None


NO_HINTS: Final = Hints(read_only=None, destructive=None, idempotent=None, open_world=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    title: str
    description: str
    parameters: Mapping[str, Json]
    hints: Hints
    action: Mapping[str, Json]


@dataclass(frozen=True, slots=True, kw_only=True)
class Listed:
    source: str
    commands: tuple[Command, ...]
    note: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Unlisted:
    source: str
    reason: str


type Listing = Listed | Unlisted
