from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from aican.features.control.abilities.take_orders.domain.orders import Notification, Refused
from aican.features.control.abilities.take_orders.domain.ports import Bridge
from aican.features.control.abilities.take_orders.implementation.take_orders import TakenOrders

EXPIRIES: Final = {"timer": 60.0}


@dataclass(slots=True)
class FakeBridge:
    asked: list[str | Notification] = field(default_factory=list[str | Notification])

    def cut(self) -> None:
        self.asked.append("cut")

    def notify(self, notification: Notification, /) -> None:
        self.asked.append(notification)


def expiries() -> Mapping[str, float]:
    return EXPIRIES


def taken(bridge: Bridge) -> TakenOrders:
    return TakenOrders(bridge=bridge, expiries=expiries)


def test_a_cut_reaches_the_bridge() -> None:
    bridge = FakeBridge()
    taken(bridge).cut()
    assert bridge.asked == ["cut"]


def test_a_notification_of_a_known_kind_reaches_the_bridge_with_its_delay() -> None:
    bridge = FakeBridge()
    assert taken(bridge).notify("Your tea is ready.", "timer") is None
    assert bridge.asked == [Notification(sentence="Your tea is ready.", kind="timer", expires_after=60.0)]


def test_a_notification_of_an_unknown_kind_is_refused_and_reaches_nothing() -> None:
    bridge = FakeBridge()
    refused = taken(bridge).notify("Your tea is ready.", "alarm")
    assert (refused, bridge.asked) == (
        Refused(name="UnknownKind", reason="unknown kind 'alarm': the kinds are timer"),
        [],
    )


def test_the_delays_are_those_of_the_moment() -> None:
    bridge = FakeBridge()
    delays = {"timer": 60.0}
    orders = TakenOrders(bridge=bridge, expiries=lambda: delays)
    delays["task"] = 5.0
    assert orders.notify("Done.", "task") is None
