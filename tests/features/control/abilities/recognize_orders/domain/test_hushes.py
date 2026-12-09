from typing import Final

from aican.features.control.abilities.recognize_orders.domain.direct_orders import Aim, standard_order
from aican.features.control.abilities.recognize_orders.domain.hushes import HUSH, UNHUSH, Hush, changes, on_channel
from aican.features.control.domain.running import Running

ONE: Final = Running(alias="One", name="org.mpris.MediaPlayer2.one", active=True, rank=None)
TWO: Final = Running(alias="Two", name="org.mpris.MediaPlayer2.two", active=True, rank=None)
CHANNELS: Final = {"programs": frozenset({"One"}), "alarm": frozenset({"Two"})}


def aim_of(intent: str) -> Aim | None:
    order = standard_order(intent)
    return None if order is None else order.aim


def test_a_hush_pauses_every_tool_that_plays() -> None:
    assert aim_of(HUSH.intent) is Aim.EVERY_ACTIVE


def test_the_end_of_a_hush_resumes_what_the_bridge_paused() -> None:
    assert aim_of(UNHUSH.intent) is Aim.PAUSED_BY_THE_BRIDGE


def test_the_tools_of_a_channel_are_those_declared_on_it() -> None:
    assert on_channel((ONE, TWO), frozenset({"Two"})) == (TWO,)


def test_a_channel_newly_hushed_is_hushed() -> None:
    assert changes(frozenset(), frozenset({"programs"}), CHANNELS) == (Hush(aliases=frozenset({"One"}), hushed=True),)


def test_a_channel_no_longer_hushed_is_heard_again() -> None:
    assert changes(frozenset({"programs"}), frozenset(), CHANNELS) == (Hush(aliases=frozenset({"One"}), hushed=False),)


def test_a_channel_still_hushed_changes_nothing() -> None:
    assert changes(frozenset({"programs"}), frozenset({"programs", "alarm"}), CHANNELS) == (
        Hush(aliases=frozenset({"Two"}), hushed=True),
    )


def test_a_channel_no_tool_is_declared_on_changes_nothing() -> None:
    assert changes(frozenset(), frozenset({"notification"}), CHANNELS) == ()
