from typing import Final

from aican.features.control.abilities.serve_tools.domain.one_instance import (
    Presence,
    Step,
    left,
    next_step,
    opened,
    told,
    unopened,
)
from aican.features.control.domain.ports import Done, Failed

NAME: Final = "the player"
FREE: Final = Presence(name=NAME, running=False, strays=())
RUNNING: Final = Presence(name=NAME, running=True, strays=())
FIP: Final = "https://radio.example/fip"
SONG: Final = "/home/me/song.ogg"
STRAYS: Final = ("the player 2", "the player 3")


def test_a_tool_that_does_not_run_is_launched() -> None:
    assert next_step(FREE, (FIP,)) is Step.LAUNCH


def test_a_tool_that_does_not_run_is_launched_without_targets() -> None:
    assert next_step(FREE, ()) is Step.LAUNCH


def test_a_running_tool_without_targets_is_left_as_it_is() -> None:
    assert next_step(RUNNING, ()) is Step.LEAVE


def test_a_running_tool_is_asked_to_open_the_targets() -> None:
    assert next_step(RUNNING, (FIP,)) is Step.OPEN


def test_a_tool_left_as_it_is_is_said_to_run_already() -> None:
    assert left("vlc", RUNNING) == Done(value="vlc already runs under the player: nothing started")


def test_targets_opened_are_said_to_be_in_the_running_tool() -> None:
    assert opened("vlc", RUNNING, (FIP, SONG)) == Done(
        value=f"vlc already runs under the player: opened {FIP}, {SONG} in it, nothing started"
    )


def test_targets_nothing_opens_are_said_to_be_left() -> None:
    assert unopened("vlc", RUNNING, (FIP, SONG)) == Failed(
        reason=(
            f"vlc already runs under the player and none of its accepted commands opens {FIP}, {SONG}: nothing started"
        )
    )


def test_an_outcome_without_strays_is_told_as_it_is() -> None:
    assert told(Done(value=None), ()) == Done(value=None)


def test_strays_are_told_after_a_launch() -> None:
    assert told(Done(value=None), STRAYS) == Done(
        value="done; also running under the player 2, the player 3, which the bridge does not drive"
    )


def test_strays_are_told_after_what_was_said() -> None:
    assert told(Done(value="opened"), STRAYS) == Done(
        value="opened; also running under the player 2, the player 3, which the bridge does not drive"
    )


def test_strays_are_told_after_a_failure() -> None:
    assert told(Failed(reason="not taken"), STRAYS) == Failed(
        reason="not taken; also running under the player 2, the player 3, which the bridge does not drive"
    )
