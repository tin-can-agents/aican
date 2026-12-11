from functools import reduce

from aican_player_mpris.domain.playback import NOT_STARTED, told
from hypothesis import given
from hypothesis import strategies as st

statuses = st.lists(st.sampled_from(["Playing", "Paused", "Stopped", "Unheard of"]))


@given(statuses)
def test_a_track_is_over_only_once_it_has_started(each: list[str]) -> None:
    playback = reduce(told, each, NOT_STARTED)
    assert playback.started or not playback.over


@given(statuses, st.sampled_from(["Playing", "Paused", "Stopped"]))
def test_a_track_over_never_goes_back(each: list[str], status: str) -> None:
    playback = reduce(told, each, NOT_STARTED)
    assert told(playback, status).over >= playback.over
