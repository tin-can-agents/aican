from typing import Final

import pytest
from pytest_bdd import parsers, scenarios, then, when

from aican.features.speaking.abilities.announce.domain.confirmations import (
    Confirmation,
    Confirmations,
    confirmation_for,
    every_confirmation,
)

scenarios("confirmations.feature")

CONFIRMATIONS: Final = Confirmations(
    general="Done.",
    by_order={
        "HassMediaPause": Confirmation(sentence="Paused.", on_channel={"programs": "Music paused."}, at_limit=None),
        "stop": Confirmation(sentence="Stopped.", on_channel={"alarm": "Alarm stopped."}, at_limit=None),
        "speak_louder": Confirmation(sentence="Voice louder.", on_channel={}, at_limit="The voice is at its loudest."),
    },
)
ORDERS: Final = {"pause": "HassMediaPause", "stop": "stop", "next": "HassMediaNext", "louder": "speak_louder"}


@pytest.fixture
def said() -> str:
    return ""


@when(parsers.re(r"an? (?P<order>\w+) of the (?P<channel>\w+) has run"), target_fixture="said")
def ran_on_a_channel(order: str, channel: str) -> str:
    return confirmation_for(CONFIRMATIONS, ORDERS[order], channel, at_limit=False)


@when(parsers.re(r"an? (?P<order>\w+) has run"), target_fixture="said")
def ran(order: str) -> str:
    return confirmation_for(CONFIRMATIONS, ORDERS[order], None, at_limit=False)


@when(parsers.re(r"an? (?P<order>\w+) of the (?P<channel>\w+) has met its bound"), target_fixture="said")
def met_its_bound(order: str, channel: str) -> str:
    return confirmation_for(CONFIRMATIONS, ORDERS[order], channel, at_limit=True)


@when("an order of no known type has run", target_fixture="said")
def ran_untyped() -> str:
    return confirmation_for(CONFIRMATIONS, None, None, at_limit=False)


@then(parsers.parse('the bridge says "{sentence}"'))
def the_bridge_says(said: str, sentence: str) -> None:
    assert said == sentence


@then("every confirmation is voiced at startup")
def every_one_voiced() -> None:
    assert set(every_confirmation(CONFIRMATIONS)) == {
        "Done.",
        "Paused.",
        "Music paused.",
        "Stopped.",
        "Alarm stopped.",
        "Voice louder.",
        "The voice is at its loudest.",
    }
