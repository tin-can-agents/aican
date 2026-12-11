from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from aican.features.control.abilities.serve_tools.domain.one_instance import Presence
    from aican.features.control.domain.calls import Action
    from aican.features.control.domain.ports import Failed, Outcome


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    reason: str


class Launcher(Protocol):
    def runs(self, action: Action, /) -> bool: ...
    def targets(self, action: Action, arguments: Mapping[str, object], /) -> tuple[str, ...] | Refused: ...
    async def launch(self, action: Action, targets: tuple[str, ...], /) -> Outcome: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class NoOpening:
    pass


class Application(Protocol):
    async def presence(self, actions: tuple[Action, ...], /) -> Presence | Failed: ...
    async def taken(self, name: str, /) -> Outcome: ...
    async def open_targets(self, actions: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening: ...


class Instance(Protocol):
    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome: ...
