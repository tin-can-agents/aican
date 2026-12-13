from aican_player.track import Track
from aican_player_builtin.domain.resuming import Left, taken_up

SONG = Track(location="/song.mp3", shown="/song.mp3", live=False, timeout=None)
OTHER = Track(location="/other.mp3", shown="/other.mp3", live=False, timeout=None)


def test_a_track_left_is_taken_up_where_it_was_left() -> None:
    assert taken_up(Left(track=SONG, at=12.5), SONG) == 12.5


def test_another_track_starts_from_the_beginning() -> None:
    assert taken_up(Left(track=SONG, at=12.5), OTHER) == 0.0


def test_a_track_starts_from_the_beginning_when_none_was_left() -> None:
    assert taken_up(None, SONG) == 0.0
