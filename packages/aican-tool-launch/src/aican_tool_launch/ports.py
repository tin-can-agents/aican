from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from aican_kernel.adapter import Adapter

if TYPE_CHECKING:
    from aican_tool_launch.targets import Refused

type Action = Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    action: Action
    targets: tuple[str, ...]
    environment: Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Started:
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    reason: str


type Outcome = Started | Failed


@runtime_checkable
class ToolLaunch(Protocol):
    async def launch(self, launch: Launch, /) -> Outcome: ...


@runtime_checkable
class ToolLaunchAdapter(Adapter[ToolLaunch], Protocol):
    def runs(self, action: Action, /) -> bool: ...
    def targets(self, action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused: ...
