from aican_recording.ports import Stream
from aican_recording_files.domain.streams import described, kept_streams


def test_both_streams_may_be_kept() -> None:
    assert kept_streams(heard=True, played=True) == frozenset(Stream)


def test_only_what_is_heard_may_be_kept() -> None:
    assert kept_streams(heard=True, played=False) == frozenset({Stream.HEARD})


def test_only_what_is_played_may_be_kept() -> None:
    assert kept_streams(heard=False, played=True) == frozenset({Stream.PLAYED})


def test_the_streams_kept_are_described_in_order() -> None:
    assert described(frozenset(Stream)) == "heard, played"


def test_no_stream_kept_is_described_as_nothing() -> None:
    assert described(frozenset()) == "nothing"
