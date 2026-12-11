from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class Hints:
    read_only: bool | None
    destructive: bool | None
    idempotent: bool | None
    open_world: bool | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Command:
    name: str
    title: str
    description: str
    parameters: Mapping[str, object]
    hints: Hints


@dataclass(frozen=True, slots=True, kw_only=True)
class Answer:
    text: str
    failed: bool


class Catalogue(Protocol):
    @property
    def alias(self) -> str: ...
    @property
    def version(self) -> str: ...
    @property
    def instructions(self) -> str: ...
    def commands(self) -> tuple[Command, ...]: ...
    async def call(self, name: str, arguments: Mapping[str, object], /) -> Answer: ...


@runtime_checkable
class ToolServer(Protocol):
    async def serve(self, catalogue: Catalogue, /) -> None: ...


@runtime_checkable
class ToolServerAdapter(Adapter[ToolServer], Protocol):
    pass
