import pytest
from aican_player_mpris.domain.playback import NOT_STARTED, Playback, gone, told

STARTED = Playback(started=True, over=False)


def test_a_track_that_plays_has_started() -> None:
    assert told(NOT_STARTED, "Playing") == STARTED


def test_a_track_that_stops_after_it_started_is_over() -> None:
    assert told(STARTED, "Stopped") == Playback(started=True, over=True)


@pytest.mark.parametrize("status", ["Stopped", "Paused"])
def test_a_player_that_has_not_started_the_track_yet_changes_nothing(status: str) -> None:
    assert told(NOT_STARTED, status) == NOT_STARTED


@pytest.mark.parametrize("status", ["Paused", "Playing"])
def test_a_track_paused_or_resumed_goes_on(status: str) -> None:
    assert told(STARTED, status) == STARTED


def test_a_track_over_stays_over() -> None:
    assert told(gone(STARTED), "Paused").over


def test_a_player_that_leaves_ends_its_track() -> None:
    assert gone(NOT_STARTED) == Playback(started=False, over=True)
