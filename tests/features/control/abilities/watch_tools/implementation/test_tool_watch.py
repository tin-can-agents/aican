from typing import Final

from aican.features.control.abilities.watch_tools.domain.watch import ACTIVITIES, ReadStatus, Watched
from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
from aican.features.control.domain.running import Running

PLAYER: Final = "org.mpris.MediaPlayer2.player"
PATH: Final = "/org/mpris/MediaPlayer2"
(ACTIVITY,) = ACTIVITIES
WATCHED: Final = Watched(alias="Player", destination=PLAYER, path=PATH, activity=ACTIVITY)
QUIET: Final = Watched(alias="Quiet", destination="org.example.quiet", path="/", activity=None)


def watch() -> ToolWatch:
    return ToolWatch(tools=(WATCHED, WATCHED, QUIET))


def playing() -> ToolWatch:
    found = watch()
    _ = found.owner_changed(PLAYER, ":1.1", fresh=False)
    found.status_read(PLAYER, "Playing", fresh=False)
    return found


def test_the_destinations_of_the_tools_are_what_is_watched() -> None:
    assert watch().destinations() == (PLAYER, PLAYER, "org.example.quiet")


def test_each_activity_is_listed_once() -> None:
    assert watch().activities() == (ACTIVITY,)


def test_a_name_of_a_tool_is_watched() -> None:
    assert (watch().watches(f"{PLAYER}.instance1"), watch().watches("org.example.other")) == (True, False)


def test_a_tool_that_appears_asks_for_its_status() -> None:
    assert watch().owner_changed(PLAYER, ":1.1", fresh=True) == (
        ReadStatus(name=PLAYER, path=PATH, activity=ACTIVITY, fresh=True),
    )


def test_a_tool_read_playing_is_active() -> None:
    assert playing().running() == (Running(alias="Player", name=PLAYER, active=True, rank=None, main=True),)


def test_a_change_of_status_is_followed() -> None:
    found = playing()
    found.status_changed(":1.1", PATH, ACTIVITY.interface, "Paused")
    assert found.running() == (Running(alias="Player", name=PLAYER, active=False, rank=None, main=True),)
