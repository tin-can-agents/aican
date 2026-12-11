from dataclasses import dataclass, field
from typing import Final

import pytest
from aican_tool_watch_dbus.domain.watch import ACTIVITIES, ReadStatus, Watched
from aican_tool_watch_dbus.implementation.following.follower import Follower

PLAYER: Final = "org.mpris.MediaPlayer2.player"
INSTANCE: Final = f"{PLAYER}.instance1"
PATH: Final = "/org/mpris/MediaPlayer2"
(ACTIVITY,) = ACTIVITIES
WATCHED: Final = Watched(alias="Player", destination=PLAYER, path=PATH, activity=ACTIVITY)
QUIET: Final = Watched(alias="Quiet", destination="org.example.quiet", path="/", activity=None)


@dataclass(slots=True)
class Told:
    told: list[tuple[object, ...]] = field(default_factory=list[tuple[object, ...]])

    def appeared(self, alias: str, name: str, /, *, declared: bool) -> None:
        self.told.append(("appeared", alias, name, declared))

    def left(self, name: str, /) -> None:
        self.told.append(("left", name))

    def played(self, name: str, /, *, active: bool, fresh: bool) -> None:
        self.told.append(("played", name, active, fresh))


def following() -> tuple[Follower, Told]:
    told = Told()
    return Follower(tools=(WATCHED, WATCHED, QUIET), watching=told), told


def appeared(name: str = PLAYER) -> tuple[Follower, Told]:
    follower, told = following()
    _ = follower.owner_changed(name, ":1.1", fresh=False)
    told.told.clear()
    return follower, told


def test_the_destinations_of_the_tools_are_what_is_watched() -> None:
    assert following()[0].destinations() == (PLAYER, PLAYER, "org.example.quiet")


def test_each_activity_is_listed_once() -> None:
    assert following()[0].activities() == (ACTIVITY,)


def test_a_name_of_a_tool_is_watched() -> None:
    follower, _ = following()
    assert (follower.watches(INSTANCE), follower.watches("org.example.other")) == (True, False)


def test_a_tool_that_appears_asks_for_its_status() -> None:
    assert following()[0].owner_changed(PLAYER, ":1.1", fresh=True) == (
        ReadStatus(name=PLAYER, path=PATH, activity=ACTIVITY, fresh=True),
    )


@pytest.mark.parametrize(("name", "declared"), [(PLAYER, True), (INSTANCE, False)])
def test_a_tool_that_appears_is_told_with_its_name(name: str, *, declared: bool) -> None:
    follower, told = following()
    _ = follower.owner_changed(name, ":1.1", fresh=True)
    assert told.told == [("appeared", "Player", name, declared)]


def test_a_name_of_no_tool_tells_nothing() -> None:
    follower, told = following()
    assert (follower.owner_changed("org.example.other", ":1.1", fresh=True), told.told) == ((), [])


def test_a_tool_that_leaves_is_told() -> None:
    follower, told = appeared()
    assert (follower.owner_changed(PLAYER, "", fresh=True), told.told) == ((), [("left", PLAYER)])


def test_what_a_tool_that_left_signals_is_not_told() -> None:
    follower, told = appeared()
    _ = follower.owner_changed(PLAYER, "", fresh=True)
    follower.status_changed(":1.1", PATH, ACTIVITY.interface, "Playing")
    assert told.told == [("left", PLAYER)]


@pytest.mark.parametrize("fresh", [True, False])
def test_the_status_read_is_told(*, fresh: bool) -> None:
    follower, told = appeared()
    follower.status_read(PLAYER, "Playing", fresh=fresh)
    assert told.told == [("played", PLAYER, True, fresh)]


def test_a_change_of_status_is_told_as_fresh() -> None:
    follower, told = appeared()
    follower.status_changed(":1.1", PATH, ACTIVITY.interface, "Paused")
    assert told.told == [("played", PLAYER, False, True)]


def test_a_status_read_after_a_signal_is_not_told() -> None:
    follower, told = appeared()
    follower.status_changed(":1.1", PATH, ACTIVITY.interface, "Playing")
    follower.status_read(PLAYER, "Paused", fresh=False)
    assert told.told == [("played", PLAYER, True, True)]


def test_what_is_seen_of_a_tool_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    follower, _ = appeared()
    _ = follower.owner_changed(PLAYER, "", fresh=True)
    assert caplog.messages == [f"watched tools: {PLAYER} is owned by :1.1", f"watched tools: {PLAYER} is gone"]
