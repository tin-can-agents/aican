from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from aican.features.control.abilities.recognize_orders.domain.direct_orders import Intent
    from aican.features.control.domain.running import Running


class Grammar(Protocol):
    @property
    def sentences(self) -> tuple[str, ...]: ...
    def __call__(self, text: str, /) -> Intent | None: ...


class Closeness(Protocol):
    def __call__(self) -> float: ...


class Players(Protocol):
    def __call__(self) -> tuple[Running, ...]: ...


class Hushing(Protocol):
    async def hush(self, aliases: frozenset[str], /, *, hushed: bool) -> None: ...


class Levels(Protocol):
    def __call__(self, channel: str, /, *, louder: bool) -> bool: ...


class Resuming(Protocol):
    def __call__(self) -> None: ...
