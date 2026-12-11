from typing import Final

from aican.features.control.abilities.recognize_orders.domain.hushes import HUSH, UNHUSH, Hush, changes, on_channel
from aican.features.control.abilities.recognize_orders.domain.standards import Aim, aim_of
from aican.features.control.domain.running import Running
from tests.features.control.abilities.recognize_orders.domain.test_standards import STANDARDS

ONE: Final = Running(alias="One", name="org.example.Media.one", active=True, rank=None, main=True)
TWO: Final = Running(alias="Two", name="org.example.Media.two", active=True, rank=None, main=True)
CHANNELS: Final = {"programs": frozenset({"One"}), "alarm": frozenset({"Two"})}


def test_a_hush_pauses_every_tool_that_plays() -> None:
    assert aim_of(STANDARDS, HUSH.intent) is Aim.EVERY_ACTIVE


def test_the_end_of_a_hush_resumes_what_the_bridge_paused() -> None:
    assert aim_of(STANDARDS, UNHUSH.intent) is Aim.PAUSED_BY_THE_BRIDGE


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
