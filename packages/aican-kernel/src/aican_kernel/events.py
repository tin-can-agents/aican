from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aican_kernel.problems import Problem


@dataclass(frozen=True, slots=True, kw_only=True)
class Starting:
    brick: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Ready:
    brick: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    brick: str
    problem: Problem


@dataclass(frozen=True, slots=True, kw_only=True)
class Stopped:
    brick: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Reloaded:
    changed: frozenset[str]


type Event = Starting | Ready | Failed | Stopped | Reloaded
