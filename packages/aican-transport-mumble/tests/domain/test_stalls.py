import pytest
from aican_transport_mumble.domain.stalls import (
    NOTHING_HEARD,
    Following,
    Heard,
    Recovery,
    Stall,
    followed,
    recovered,
    recovery_after,
    skipped,
    stall,
)


def arrived(at: float, frame_number: int, *, last: bool = False) -> Heard:
    return Heard(samples=960, at=at, frame_number=frame_number, last=last)


def test_the_first_frame_is_never_a_stall() -> None:
    assert stall(None, arrived(1.0, 0)) is None


def test_frames_arriving_every_twenty_milliseconds_are_not_a_stall() -> None:
    assert stall(arrived(1.0, 0), arrived(1.02, 2)) is None


def test_a_long_wait_in_the_middle_of_speech_is_a_stall() -> None:
    assert stall(arrived(1.0, 0), arrived(1.5, 2)) == Stall(waited=0.5, frames_skipped=0)


def test_a_stall_tells_the_frames_skipped() -> None:
    assert stall(arrived(1.0, 0), arrived(1.5, 8)) == Stall(waited=0.5, frames_skipped=6)


def test_the_pause_after_the_end_of_a_transmission_is_not_a_stall() -> None:
    assert stall(arrived(1.0, 0, last=True), arrived(5.0, 2)) is None


def test_nothing_is_skipped_before_the_first_frame() -> None:
    assert skipped(None, arrived(1.0, 7)) == 0


def test_nothing_is_skipped_after_the_end_of_a_transmission() -> None:
    assert skipped(arrived(1.0, 0, last=True), arrived(1.02, 9)) == 0


def test_a_frame_number_that_goes_back_skips_nothing() -> None:
    assert skipped(arrived(1.0, 10), arrived(1.02, 0)) == 0


def test_the_recovery_starts_with_the_audio_of_the_frame_after_the_stall() -> None:
    assert recovery_after(arrived(1.5, 2)) == Recovery(since=1.5, audio=0.02)


def test_a_frame_within_the_window_adds_its_audio_to_the_recovery() -> None:
    assert recovered(Recovery(since=1.5, audio=0.02), arrived(1.52, 4)) == Recovery(since=1.5, audio=0.04)


def test_a_frame_after_the_window_ends_the_recovery() -> None:
    assert recovered(Recovery(since=1.5, audio=0.02), arrived(1.8, 4)) is None


def test_audio_arriving_at_its_own_pace_recovers_at_real_time() -> None:
    assert Recovery(since=1.5, audio=0.2).pace == pytest.approx(1.0)


def test_held_back_audio_arriving_in_a_burst_recovers_faster_than_real_time() -> None:
    assert Recovery(since=1.5, audio=2.4).pace == pytest.approx(12.0)


def test_a_wait_of_exactly_the_threshold_is_not_a_stall() -> None:
    assert stall(arrived(0.0, 0), arrived(0.1, 2)) is None


def test_the_wait_of_a_stall_is_rounded_to_the_microsecond() -> None:
    assert stall(arrived(0.0, 0), arrived(0.12345678, 2)) == Stall(waited=0.123457, frames_skipped=0)


def test_a_frame_at_the_end_of_the_window_ends_the_recovery() -> None:
    assert recovered(Recovery(since=0.0, audio=0.02), arrived(0.2, 4)) is None


def test_the_audio_of_a_recovery_is_rounded_to_the_microsecond() -> None:
    assert recovered(Recovery(since=1.5, audio=0.12345678), arrived(1.52, 4)) == Recovery(since=1.5, audio=0.143457)


def test_the_first_frame_stands_at_the_samples_counted() -> None:
    assert followed(NOTHING_HEARD, arrived(1.0, 7), 480).position == 480


def test_a_frame_stands_after_the_samples_of_the_frames_skipped() -> None:
    following = Following(previous=arrived(1.0, 0), recovery=None)
    assert followed(following, arrived(1.02, 8), 960).position == 960 + 6 * 480


def test_a_frame_heard_is_the_previous_one_of_the_next() -> None:
    assert followed(NOTHING_HEARD, arrived(1.0, 7), 0).following == Following(previous=arrived(1.0, 7), recovery=None)


def test_a_frame_on_time_tells_no_stall() -> None:
    assert followed(Following(previous=arrived(1.0, 0), recovery=None), arrived(1.02, 2), 0).stalled is None


def test_a_stall_starts_a_recovery() -> None:
    step = followed(Following(previous=arrived(1.0, 0), recovery=None), arrived(1.5, 8), 0)
    assert (step.stalled, step.following.recovery) == (
        Stall(waited=0.5, frames_skipped=6),
        Recovery(since=1.5, audio=0.02),
    )


RECOVERING = Following(previous=arrived(1.5, 2), recovery=Recovery(since=1.5, audio=0.02))


def test_a_recovery_goes_on_without_being_told() -> None:
    step = followed(RECOVERING, arrived(1.52, 4), 0)
    assert (step.ended, step.following.recovery) == (None, Recovery(since=1.5, audio=0.04))


def test_a_recovery_that_ends_is_told() -> None:
    late = Following(previous=arrived(1.69, 2), recovery=Recovery(since=1.5, audio=0.02))
    step = followed(late, arrived(1.75, 4), 0)
    assert (step.ended, step.following.recovery) == (Recovery(since=1.5, audio=0.02), None)


def test_a_new_stall_ends_the_recovery_and_starts_another() -> None:
    step = followed(RECOVERING, arrived(1.65, 4), 0)
    assert (step.ended, step.following.recovery) == (Recovery(since=1.5, audio=0.02), Recovery(since=1.65, audio=0.02))


def test_the_end_of_a_transmission_lets_the_recovery_go_on() -> None:
    step = followed(RECOVERING, arrived(1.52, 4, last=True), 0)
    assert step.following.recovery == Recovery(since=1.5, audio=0.04)
