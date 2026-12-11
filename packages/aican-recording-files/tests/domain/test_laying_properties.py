import itertools
from datetime import UTC, datetime

from aican_recording.ports import Sound, Stream, Take
from aican_recording_files.domain.laying import expired, file_name, laid, longest_gap
from hypothesis import given
from hypothesis import strategies as st

RATE = 100
JITTER = 0.05

spaced = st.lists(
    st.tuples(st.binary(min_size=1, max_size=4).map(lambda pcm: pcm * 2), st.floats(min_value=0.0, max_value=1.5)),
    min_size=1,
)
takes = spaced.map(
    lambda each: Take(
        stream=Stream.HEARD,
        start=each[0][1],
        sounds=tuple(
            Sound(pcm=pcm, at=at)
            for (pcm, _), at in zip(each, itertools.accumulate(gap for _, gap in each), strict=True)
        ),
    )
)


def sample_bytes(seconds: float) -> int:
    return round(seconds * RATE) * 2


@given(takes)
def test_a_laid_take_holds_all_its_sounds(take: Take) -> None:
    assert len(laid(take, RATE, JITTER)) >= sum(len(sound.pcm) for sound in take.sounds)


@given(takes)
def test_a_laid_take_ends_with_its_last_sound(take: Take) -> None:
    assert laid(take, RATE, JITTER).endswith(take.sounds[-1].pcm)


@given(takes)
def test_a_laid_take_lasts_at_least_as_long_as_its_sounds_spread_over_time(take: Take) -> None:
    spread = sample_bytes(take.sounds[-1].at - take.start)
    assert len(laid(take, RATE, JITTER)) >= spread - sample_bytes(JITTER) + len(take.sounds[-1].pcm)


@given(takes)
def test_a_laid_take_is_made_of_whole_samples(take: Take) -> None:
    assert len(laid(take, RATE, JITTER)) % 2 == 0


days = st.lists(st.dates().map(lambda day: day.isoformat()), unique=True)


@given(days, st.integers(min_value=1, max_value=5))
def test_the_days_kept_are_the_latest_ones(each: list[str], kept: int) -> None:
    assert sorted(set(each) - set(expired(tuple(each), kept))) == sorted(each)[-kept:]


@given(takes)
def test_no_gap_between_two_sounds_is_longer_than_the_longest(take: Take) -> None:
    assert longest_gap(take) <= take.sounds[-1].at - take.start


@given(takes, st.datetimes(min_value=datetime(1000, 1, 1, tzinfo=UTC).replace(tzinfo=None)))
def test_a_take_is_filed_under_a_day_that_expires(take: Take, started: datetime) -> None:
    day, _ = file_name(take, started).split("/")
    assert expired((day,), 0) == (day,)
