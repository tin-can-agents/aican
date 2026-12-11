from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_tool_call.standards import Standard

type Action = Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    action: Action
    parameters: Mapping[str, object]
    arguments: Mapping[str, object]
    instance: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    value: object


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    reason: str


type Outcome = Done | Failed


@dataclass(frozen=True, slots=True, kw_only=True)
class Presence:
    name: str
    running: bool
    strays: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class NoOpening:
    pass


@runtime_checkable
class ToolCalls(Protocol):
    async def call(self, call: Call, /) -> Outcome: ...


@runtime_checkable
class Applications(Protocol):
    async def presence(self, actions: tuple[Action, ...], /) -> Presence | Failed: ...
    async def taken(self, name: str, /) -> Outcome: ...
    async def open_targets(self, actions: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening: ...


@runtime_checkable
class ToolCallAdapter(Adapter[ToolCalls], Protocol):
    @property
    def standards(self) -> tuple[Standard, ...]: ...
    def runs(self, action: Action, /) -> bool: ...
    def answers(self, action: Action, /) -> bool: ...
