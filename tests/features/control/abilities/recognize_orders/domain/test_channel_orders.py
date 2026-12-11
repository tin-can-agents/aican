from aican.features.control.abilities.recognize_orders.domain.channel_orders import (
    channel_aim,
    remembered_on_channel,
)
from aican.features.control.abilities.recognize_orders.domain.direct_orders import OnChannel
from aican.features.control.abilities.recognize_orders.domain.standards import Aim
from tests.features.control.abilities.recognize_orders.domain.test_standards import STANDARDS

PAUSED: frozenset[str] = frozenset({"org.example.Media.radio"})


def test_an_order_that_needs_a_name_reaches_every_active_tool_of_the_channel() -> None:
    assert channel_aim("stop", STANDARDS) is Aim.EVERY_ACTIVE


def test_an_order_without_a_standard_reaches_every_active_tool_of_the_channel() -> None:
    assert channel_aim("HassTurnOn", STANDARDS) is Aim.EVERY_ACTIVE


def test_an_order_with_an_aim_of_its_own_keeps_it_on_a_channel() -> None:
    assert channel_aim("HassMediaNext", STANDARDS) is Aim.LATEST_ACTIVE


def test_a_pause_aimed_at_a_channel_is_remembered_to_be_resumed() -> None:
    pause = OnChannel(intent="HassMediaPause", channel="programs", slots=())
    assert remembered_on_channel(pause, frozenset(), PAUSED, STANDARDS) == PAUSED


def test_a_resume_aimed_at_a_channel_forgets_what_it_resumed() -> None:
    resume = OnChannel(intent="HassMediaUnpause", channel="programs", slots=())
    assert remembered_on_channel(resume, PAUSED, PAUSED, STANDARDS) == frozenset()
