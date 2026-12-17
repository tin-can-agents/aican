from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.features.control.abilities.take_orders.domain.orders import Notification, Refused, notification_of, refused

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from aican.features.control.abilities.take_orders.domain.orders import Terms
    from aican.features.control.abilities.take_orders.domain.ports import Bridge


@dataclass(frozen=True, slots=True, kw_only=True)
class TakenOrders[Choice]:
    bridge: Bridge
    terms: Callable[[], Mapping[str, Terms]]
    choose: Callable[[str], Awaitable[Choice]]

    def cut(self) -> None:
        self.bridge.cut()

    def pause(self) -> None:
        self.bridge.pause()

    def resume(self) -> None:
        self.bridge.resume()

    def notify(self, sentence: str, kind: str, /) -> Refused | None:
        match notification_of(sentence, kind, self.terms()):
            case Notification() as notification:
                self.bridge.notify(notification)
                return None
            case refusal:
                return refused(refusal)

    async def choose_transport(self, name: str, /) -> Choice:
        return await self.choose(name)
