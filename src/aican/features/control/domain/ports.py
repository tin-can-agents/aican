from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.control.domain.calls import Call


@dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    value: object


@dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    reason: str


type Outcome = Done | Failed


class Calls(Protocol):
    async def call(self, call: Call, /) -> Outcome: ...
