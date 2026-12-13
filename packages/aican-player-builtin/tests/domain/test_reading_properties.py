from dataclasses import replace

from aican_player.track import Track
from aican_player_builtin.domain.reading import Read, Reading, filled, kept, opened, reopened, split, taken_back, wanted
from hypothesis import given
from hypothesis import strategies as st

SONG = Track(location="/song.mp3", shown="/song.mp3", live=False, timeout=None)

sizes = st.integers(min_value=0, max_value=64)
sounds = st.binary(max_size=64)
reads = st.builds(Read, pcm=sounds, ended=st.booleans(), reason=st.none() | st.text(max_size=8))


def under_way(*, ahead: bytes, sent: bytes, ended: bool, heard: bool) -> Reading:
    return replace(opened(SONG, 0.0), ahead=ahead, sent=sent, decoded=len(ahead), ended=ended, heard=heard)


readings = st.builds(under_way, ahead=sounds, sent=sounds, ended=st.booleans(), heard=st.booleans())


def sent_back(reading: Reading, size: int) -> Reading:
    rest, piece = split(reading, size)
    return taken_back(kept(replace(rest, sent=b""), piece, len(piece) + 1), len(piece))


@given(readings, sizes)
def test_a_split_loses_nothing(reading: Reading, size: int) -> None:
    rest, piece = split(reading, size)
    assert piece + rest.ahead == reading.ahead


@given(readings, sizes)
def test_a_split_gives_at_most_its_size(reading: Reading, size: int) -> None:
    assert len(split(reading, size)[1]) <= size


@given(readings, sizes)
def test_what_is_split_then_sent_then_taken_back_is_ahead_again(reading: Reading, size: int) -> None:
    assert sent_back(reading, size).ahead == reading.ahead


@given(readings, sounds, st.integers(min_value=1, max_value=64))
def test_what_is_kept_never_exceeds_its_size(reading: Reading, piece: bytes, size: int) -> None:
    assert len(kept(reading, piece, size).sent) <= size


@given(readings, sizes)
def test_a_reading_that_has_not_ended_wants_what_brings_it_to_the_size(reading: Reading, size: int) -> None:
    assert len(reading.ahead) + wanted(replace(reading, ended=False), size) >= size


@given(readings, reads)
def test_a_read_of_the_current_opening_adds_its_sound_ahead(reading: Reading, read: Read) -> None:
    assert filled(reading, read, reading.opening).ahead == reading.ahead + read.pcm


@given(readings, reads)
def test_a_read_never_makes_a_reading_heard_unheard(reading: Reading, read: Read) -> None:
    assert filled(reading, read, reading.opening).heard >= reading.heard


@given(readings, reads)
def test_a_read_of_an_earlier_opening_changes_nothing(reading: Reading, read: Read) -> None:
    again = reopened(reading)
    assert filled(again, read, reading.opening) == again
