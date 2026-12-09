from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_kernel.adapter import Section


class Kind(Enum):
    TEXT = "text"
    INTEGER = "integer"
    NUMBER = "number"
    FLAG = "flag"
    PATH = "path"


@dataclass(frozen=True, slots=True, kw_only=True)
class Parameter:
    name: str
    help: str
    kind: Kind
    positional: bool
    many: bool
    required: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    lines: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    message: str


type Arguments = Mapping[str, object]


class Run(Protocol):
    async def __call__(self, sections: Mapping[str, Section], arguments: Arguments, /) -> Done | Failed: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    help: str
    parameters: tuple[Parameter, ...]
    run: Run
