from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema
    from aican_kernel.problems import Problem

    from aican_tool_description.commands import Listing
    from aican_tool_description.tools import Access, Presented, Publications, Tool, Unreadable

type Keys = Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Misdeclared:
    problems: tuple[Problem, ...]


@runtime_checkable
class ToolDescription(Protocol):
    async def commands(self, tool: Tool, /) -> Listing: ...
    async def publications(self, tool: Tool, /) -> Publications | Unreadable: ...


@runtime_checkable
class ToolDescriptionAdapter(Adapter[ToolDescription], Protocol):
    @property
    def tool_schema(self) -> Schema: ...
    def declared(self, keys: Keys, /) -> Keys | Misdeclared: ...
    def presented(self, tool: Tool, /) -> Presented | None: ...
    def access(self, tool: Tool, /) -> Access | None: ...
