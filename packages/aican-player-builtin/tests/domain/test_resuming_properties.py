from aican_player.track import Track
from aican_player_builtin.domain.resuming import Left, taken_up
from hypothesis import given
from hypothesis import strategies as st

tracks = st.builds(Track, location=st.text(), shown=st.text(), live=st.booleans(), timeout=st.none())
pairs = st.lists(tracks, min_size=2, max_size=2, unique=True)
moments = st.floats(min_value=0.0, max_value=1e6)


@given(tracks, moments)
def test_a_track_left_is_always_taken_up_where_it_was_left(track: Track, at: float) -> None:
    assert taken_up(Left(track=track, at=at), track) == at


@given(pairs, moments)
def test_a_track_always_starts_over_where_a_different_one_was_left(two: list[Track], at: float) -> None:
    assert taken_up(Left(track=two[0], at=at), two[1]) == 0.0
