from aican.features.control.abilities.recognize_orders.domain.channel_orders import (
    channel_aim,
    remembered_on_channel,
)
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Aim, OnChannel

PAUSED: frozenset[str] = frozenset({"org.mpris.MediaPlayer2.radio"})


def test_an_order_that_needs_a_name_reaches_every_active_tool_of_the_channel() -> None:
    assert channel_aim("stop") is Aim.EVERY_ACTIVE


def test_an_order_without_a_standard_reaches_every_active_tool_of_the_channel() -> None:
    assert channel_aim("HassTurnOn") is Aim.EVERY_ACTIVE


def test_an_order_with_an_aim_of_its_own_keeps_it_on_a_channel() -> None:
    assert channel_aim("HassMediaNext") is Aim.LATEST_ACTIVE


def test_a_pause_aimed_at_a_channel_is_remembered_to_be_resumed() -> None:
    pause = OnChannel(intent="HassMediaPause", channel="programs", slots=())
    assert remembered_on_channel(pause, frozenset(), PAUSED) == PAUSED


def test_a_resume_aimed_at_a_channel_forgets_what_it_resumed() -> None:
    resume = OnChannel(intent="HassMediaUnpause", channel="programs", slots=())
    assert remembered_on_channel(resume, PAUSED, PAUSED) == frozenset()
