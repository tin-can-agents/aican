from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican.features.control.abilities.serve_tools.domain.one_instance import Presence
    from aican.features.control.domain.calls import Action, Launch, Start
    from aican.features.control.domain.ports import Failed, Outcome


class Launcher(Protocol):
    async def launch(self, launch: Launch, /) -> Outcome: ...


class Starter(Protocol):
    async def start(self, start: Start, /) -> Outcome: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class NoOpening:
    pass


class Application(Protocol):
    async def presence(self, actions: tuple[Action, ...], /) -> Presence | Failed: ...
    async def taken(self, name: str, /) -> Outcome: ...
    async def open_targets(self, actions: tuple[Action, ...], targets: tuple[str, ...], /) -> Outcome | NoOpening: ...


class Instance(Protocol):
    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome: ...
