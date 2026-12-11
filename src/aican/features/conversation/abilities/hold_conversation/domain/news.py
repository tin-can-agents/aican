from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.features.conversation.domain.turn_taking import BridgeCut, EndingHeld, NotificationMissed, NotificationSaid

if TYPE_CHECKING:
    from aican.features.conversation.domain.turn_taking import News, RanOrder


@dataclass(frozen=True, slots=True, kw_only=True)
class NewsWording:
    cut_while_talking: str
    cut_while_silent: str
    notification_said: str
    notification_missed: str
    order_ran: str
    ending_held: str


def order_told(order: RanOrder, wording: NewsWording) -> str:
    return wording.order_ran.format(order=order.text, time=order.at.isoformat(timespec="seconds"))


def told(news: News, wording: NewsWording) -> str:
    match news:
        case BridgeCut(talking=True):
            return wording.cut_while_talking
        case BridgeCut():
            return wording.cut_while_silent
        case NotificationSaid(kind=kind):
            return wording.notification_said.format(kind=kind)
        case NotificationMissed(kind=kind):
            return wording.notification_missed.format(kind=kind)
        case EndingHeld():
            return wording.ending_held
        case _:
            assert_never(news)
