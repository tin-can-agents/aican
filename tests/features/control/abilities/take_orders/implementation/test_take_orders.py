from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

import pytest

from aican.features.control.abilities.take_orders.domain.orders import Notification, Refused, Terms
from aican.features.control.abilities.take_orders.domain.ports import Bridge
from aican.features.control.abilities.take_orders.implementation.take_orders import TakenOrders

TIMER: Final = Terms(expires_after=60.0, uninterruptible_for=0.0)
TERMS: Final = {"timer": TIMER}


@dataclass(slots=True)
class FakeBridge:
    asked: list[str | Notification] = field(default_factory=list[str | Notification])

    def cut(self) -> None:
        self.asked.append("cut")

    def pause(self) -> None:
        self.asked.append("pause")

    def resume(self) -> None:
        self.asked.append("resume")

    def notify(self, notification: Notification, /) -> None:
        self.asked.append(notification)


def terms() -> Mapping[str, Terms]:
    return TERMS


async def chosen(name: str) -> str:
    return f"chosen: {name}"


def taken(bridge: Bridge) -> TakenOrders[str]:
    return TakenOrders(bridge=bridge, terms=terms, choose=chosen)


@pytest.mark.anyio
async def test_a_transport_chosen_is_asked_of_whoever_chooses_it() -> None:
    assert await taken(FakeBridge()).choose_transport("pipewire") == "chosen: pipewire"


def test_a_cut_reaches_the_bridge() -> None:
    bridge = FakeBridge()
    taken(bridge).cut()
    assert bridge.asked == ["cut"]


def test_a_resume_reaches_the_bridge() -> None:
    bridge = FakeBridge()
    taken(bridge).resume()
    assert bridge.asked == ["resume"]


def test_a_pause_reaches_the_bridge() -> None:
    bridge = FakeBridge()
    taken(bridge).pause()
    assert bridge.asked == ["pause"]


def test_a_notification_of_a_known_kind_reaches_the_bridge_on_its_terms() -> None:
    bridge = FakeBridge()
    assert taken(bridge).notify("Your tea is ready.", "timer") is None
    assert bridge.asked == [Notification(sentence="Your tea is ready.", kind="timer", terms=TIMER)]


def test_a_notification_of_an_unknown_kind_is_refused_and_reaches_nothing() -> None:
    bridge = FakeBridge()
    refused = taken(bridge).notify("Your tea is ready.", "alarm")
    assert (refused, bridge.asked) == (
        Refused(name="UnknownKind", reason="unknown kind 'alarm': the kinds are timer"),
        [],
    )


def test_the_terms_are_those_of_the_moment() -> None:
    bridge = FakeBridge()
    latest = {"timer": TIMER}
    orders = TakenOrders(bridge=bridge, terms=lambda: latest, choose=chosen)
    latest["task"] = Terms(expires_after=5.0, uninterruptible_for=3.0)
    assert orders.notify("Done.", "task") is None
