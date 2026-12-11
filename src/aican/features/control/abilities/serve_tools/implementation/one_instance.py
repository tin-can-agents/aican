from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.features.control.abilities.serve_tools.domain.one_instance import (
    Presence,
    Step,
    left,
    next_step,
    opened,
    told,
    unopened,
)
from aican.features.control.abilities.serve_tools.domain.ports import NoOpening
from aican.features.control.domain.ports import Failed, Outcome

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican.features.control.abilities.serve_tools.domain.ports import Application
    from aican.features.control.domain.calls import Action


@dataclass(frozen=True, slots=True, kw_only=True)
class OneInstance:
    alias: str
    actions: tuple[Action, ...]
    application: Application

    async def _opened(self, presence: Presence, targets: tuple[str, ...]) -> Outcome:
        outcome = await self.application.open_targets(self.actions, targets)
        match outcome:
            case NoOpening():
                return unopened(self.alias, presence, targets)
            case Failed():
                return outcome
            case _:
                return opened(self.alias, presence, targets)

    async def _outcome(
        self, presence: Presence, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]]
    ) -> Outcome:
        step = next_step(presence, targets)
        match step:
            case Step.LAUNCH:
                started = await start()
                return started if isinstance(started, Failed) else await self.application.taken(presence.name)
            case Step.OPEN:
                return await self._opened(presence, targets)
            case Step.LEAVE:
                return left(self.alias, presence)
            case _:
                assert_never(step)

    async def launch(self, targets: tuple[str, ...], start: Callable[[], Awaitable[Outcome]], /) -> Outcome:
        presence = await self.application.presence(self.actions)
        if isinstance(presence, Failed):
            return presence
        return told(await self._outcome(presence, targets, start), presence.strays)
