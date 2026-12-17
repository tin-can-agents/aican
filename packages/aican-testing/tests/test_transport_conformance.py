import pytest
from aican_testing.transport_conformance import (
    anonymous_messages,
    backwards,
    broken_blocks,
    missing,
    nothing_wrong,
    stray,
    uncounted,
    unread,
    unwritten,
)
from aican_transport.received import Frame, Speaker, Written

SOMEONE = Speaker(id="someone", name="Someone")


def frame(*, position: int, at: float) -> Frame:
    return Frame(pcm=bytes(960), at=at, position=position, speaker=SOMEONE)


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="first\nsecond"):
        nothing_wrong(["first", "second"])


def test_a_size_that_is_not_a_whole_number_of_ten_milliseconds_is_wrong() -> None:
    assert broken_blocks([960, 100, 0]) == [
        "100 bytes is not a whole number of 10 ms",
        "0 bytes is not a whole number of 10 ms",
    ]


def test_a_position_that_does_not_count_the_samples_before_it_is_wrong() -> None:
    assert uncounted([frame(position=0, at=0.0), frame(position=100, at=0.01)]) == [
        "position 100 follows 0 and its 480 samples"
    ]


def test_a_frame_captured_before_the_one_it_follows_is_wrong() -> None:
    assert backwards([frame(position=0, at=1.0), frame(position=480, at=0.5)]) == [
        "captured at 0.5 after a frame captured at 1.0"
    ]


def test_too_few_frames_is_wrong() -> None:
    assert missing([], 2) == ["0 frames received instead of 2"]


def message(text: str, *, by: Speaker = SOMEONE) -> Written:
    return Written(speaker=by, text=text)


def test_a_transport_that_carries_text_and_could_not_write_is_wrong() -> None:
    assert unwritten(carries=True, written=False) == ["a transport that carries text could not write a message"]


def test_a_transport_that_carries_text_and_wrote_is_right() -> None:
    assert unwritten(carries=True, written=True) == []


def test_a_transport_that_does_not_carry_text_may_write_or_not() -> None:
    assert unwritten(carries=False, written=False) == []


def test_a_message_expected_and_not_delivered_by_a_transport_that_carries_text_is_wrong() -> None:
    assert unread([message("Other")], "Hello", carries=True) == ["the message 'Hello' written in the room never came"]


def test_a_message_expected_and_delivered_is_right() -> None:
    assert unread([message("Other"), message("Hello")], "Hello", carries=True) == []


def test_a_transport_that_does_not_carry_text_is_expected_to_deliver_nothing() -> None:
    assert unread([], "Hello", carries=False) == []


def test_a_message_delivered_by_a_transport_that_does_not_carry_text_is_wrong() -> None:
    assert stray([frame(position=0, at=0.0), message("Hello")], carries=False) == [
        "a transport that does not carry text delivered 'Hello', written by someone"
    ]


def test_a_message_delivered_by_a_transport_that_carries_text_is_right() -> None:
    assert stray([message("Hello")], carries=True) == []


def test_a_message_that_names_no_writer_is_wrong() -> None:
    assert anonymous_messages([message("Hello", by=Speaker(id="", name=""))]) == [
        "the message 'Hello' names no speaker"
    ]
