from dataclasses import replace

from aican_player.track import Track
from aican_player_builtin.domain.reading import (
    Read,
    Reading,
    filled,
    kept,
    opened,
    position,
    reopened,
    split,
    taken_back,
    wanted,
)

SONG = Track(location="/song.mp3", shown="/song.mp3", live=False, timeout=None)


def fresh() -> Reading:
    return opened(SONG, 3.0)


def reading(*, ahead: bytes = b"", sent: bytes = b"", decoded: int = 0, ended: bool = False) -> Reading:
    return replace(fresh(), ahead=ahead, sent=sent, decoded=decoded, ended=ended)


def test_a_track_opened_has_read_nothing_yet() -> None:
    assert fresh() == Reading(
        track=SONG,
        start=3.0,
        opening=0,
        decoded=0,
        ahead=b"",
        sent=b"",
        ended=False,
        heard=False,
        reason=None,
    )


def test_a_reading_wants_what_it_misses_of_a_size() -> None:
    assert wanted(reading(ahead=b"ab"), 5) == 3


def test_a_reading_that_holds_a_size_wants_nothing() -> None:
    assert wanted(reading(ahead=b"abcdef"), 5) == 0


def test_a_reading_that_ended_wants_nothing() -> None:
    assert wanted(reading(ended=True), 5) == 0


def test_what_is_read_goes_after_what_is_ahead() -> None:
    assert filled(reading(ahead=b"ab"), Read(pcm=b"cd", ended=False, reason=None), 0).ahead == b"abcd"


def test_what_is_read_counts_as_decoded() -> None:
    assert filled(reading(decoded=2), Read(pcm=b"cd", ended=False, reason=None), 0).decoded == 4


def test_a_read_that_ends_ends_the_reading_and_says_why() -> None:
    read = filled(fresh(), Read(pcm=b"", ended=True, reason="cut"), 0)
    assert (read.ended, read.reason) == (True, "cut")


def test_a_read_with_sound_is_heard() -> None:
    assert filled(fresh(), Read(pcm=b"a", ended=False, reason=None), 0).heard


def test_a_read_without_sound_is_not_heard() -> None:
    assert not filled(fresh(), Read(pcm=b"", ended=True, reason=None), 0).heard


def test_a_reading_heard_stays_heard() -> None:
    assert filled(replace(fresh(), heard=True), Read(pcm=b"", ended=True, reason=None), 0).heard


def test_a_read_of_a_reading_opened_again_meanwhile_is_forgotten() -> None:
    again = reopened(fresh())
    assert filled(again, Read(pcm=b"ab", ended=True, reason="cut"), 0) == again


def test_a_reading_opened_again_forgets_what_was_ahead_and_how_it_ended() -> None:
    again = reopened(replace(fresh(), ahead=b"ab", ended=True, reason="cut"))
    assert (again.ahead, again.ended, again.reason) == (b"", False, None)


def test_a_reading_opened_again_is_another_opening() -> None:
    assert reopened(fresh()).opening == 1


def test_a_reading_opened_again_keeps_what_it_decoded() -> None:
    assert reopened(reading(decoded=4)).decoded == 4


def test_a_split_gives_the_first_bytes_ahead() -> None:
    assert split(reading(ahead=b"abcd"), 3)[1] == b"abc"


def test_a_split_keeps_the_rest_ahead() -> None:
    assert split(reading(ahead=b"abcd"), 3)[0].ahead == b"d"


def test_what_is_sent_is_kept_up_to_a_size() -> None:
    assert kept(reading(sent=b"abc"), b"de", 4).sent == b"bcde"


def test_taking_back_puts_the_last_bytes_sent_ahead_again() -> None:
    assert taken_back(reading(ahead=b"e", sent=b"abcd"), 2).ahead == b"cde"


def test_taking_back_more_than_was_sent_puts_all_of_it_ahead_again() -> None:
    assert taken_back(reading(ahead=b"e", sent=b"abcd"), 9).ahead == b"abcde"


def test_taking_back_nothing_puts_nothing_ahead_again() -> None:
    assert taken_back(reading(ahead=b"e", sent=b"abcd"), 0).ahead == b"e"


def test_taking_back_forgets_what_was_sent() -> None:
    assert taken_back(reading(sent=b"abcd"), 2).sent == b""


def test_the_position_counts_from_the_start_what_was_decoded_and_is_no_longer_ahead() -> None:
    assert position(reading(ahead=b"ab", decoded=10), 4) == 5.0
