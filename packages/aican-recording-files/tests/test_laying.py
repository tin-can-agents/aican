from datetime import UTC, datetime
from pathlib import PurePath

import pytest
from aican_recording.ports import Sound, Stream, Take
from aican_recording_files.laying import expired, file_name, laid, longest_gap

TWENTY_MS = bytes(1920)


def sound(at: float, pcm: bytes = TWENTY_MS) -> Sound:
    return Sound(pcm=pcm, at=at)


def take_of(*sounds: Sound, stream: Stream = Stream.HEARD) -> Take:
    return Take(stream=stream, start=sounds[0].at, sounds=sounds)


def test_the_longest_gap_between_sounds_is_told() -> None:
    assert longest_gap(take_of(sound(1.0), sound(1.3), sound(1.32))) == pytest.approx(0.3)


def test_a_take_of_one_sound_has_no_gap() -> None:
    assert longest_gap(take_of(sound(1.0))) == 0.0


def test_sounds_that_follow_each_other_are_laid_end_to_end() -> None:
    take = take_of(sound(1.0, b"\x01\x00" * 100), sound(1.01, b"\x02\x00" * 100))
    assert laid(take, rate=10000, jitter=0.0) == b"\x01\x00" * 100 + b"\x02\x00" * 100


def test_the_silence_between_two_sounds_is_laid_between_them() -> None:
    take = take_of(sound(1.0, b"\x01\x00" * 100), sound(1.5, b"\x02\x00" * 100))
    assert laid(take, rate=10000, jitter=0.01) == b"\x01\x00" * 100 + bytes(2 * 4900) + b"\x02\x00" * 100


def test_a_sound_late_by_no_more_than_the_jitter_follows_the_previous_one() -> None:
    take = take_of(sound(1.0, b"\x01\x00" * 100), sound(1.02, b"\x02\x00" * 100))
    assert laid(take, rate=10000, jitter=0.01) == b"\x01\x00" * 100 + b"\x02\x00" * 100


def test_sounds_that_arrive_together_are_laid_one_after_the_other() -> None:
    take = take_of(sound(1.0, b"\x01\x00" * 100), sound(1.0, b"\x02\x00" * 100))
    assert laid(take, rate=10000, jitter=0.0) == b"\x01\x00" * 100 + b"\x02\x00" * 100


def test_a_take_is_filed_under_the_day_it_started() -> None:
    started = datetime(2026, 11, 10, 7, 5, 9, 120_000, tzinfo=UTC)
    assert file_name(take_of(sound(1.0)), started).parent == PurePath("2026-11-10")


def test_a_take_is_named_after_the_time_it_started_to_the_millisecond_and_its_stream() -> None:
    started = datetime(2026, 11, 10, 7, 5, 9, 500_400, tzinfo=UTC)
    assert file_name(take_of(sound(1.0), stream=Stream.PLAYED), started).name == "070509.500-played.wav"


DAYS = ("2026-11-28", "2026-11-30", "2026-11-29")


def test_the_days_beyond_those_kept_have_expired() -> None:
    assert expired(DAYS, kept=2) == ("2026-11-28",)


def test_no_day_has_expired_while_fewer_are_kept_than_allowed() -> None:
    assert expired(DAYS, kept=3) == ()


def test_no_day_expires_when_every_day_is_kept() -> None:
    assert expired(DAYS, kept=None) == ()


def test_a_folder_not_named_after_a_day_never_expires() -> None:
    assert expired(("notes", "2026-11-29", "2026-11-30"), kept=1) == ("2026-11-29",)
