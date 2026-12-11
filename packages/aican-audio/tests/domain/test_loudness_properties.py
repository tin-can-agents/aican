from aican_audio.domain.loudness import integrated_of
from hypothesis import given
from hypothesis import strategies as st

LOUDNESS = st.floats(min_value=-200.0, max_value=20.0)
EARLIER = st.none() | LOUDNESS
UNTOLD = st.lists(st.dictionaries(st.sampled_from(["lavfi.r128.M", "lavfi.r128.S"]), st.text()))
MEASURES = st.lists(LOUDNESS, min_size=1)


def told(measures: list[float]) -> list[dict[str, str]]:
    return [{"lavfi.r128.I": str(each)} for each in measures]


def above_the_gate(loudness: float | None) -> bool:
    return loudness is None or loudness > -70.0


@given(UNTOLD, EARLIER)
def test_frames_that_tell_no_integrated_measure_change_nothing(
    untold: list[dict[str, str]], earlier: float | None
) -> None:
    assert integrated_of(untold, earlier) == earlier


@given(MEASURES, EARLIER)
def test_a_loudness_is_the_last_measure_or_nothing(measures: list[float], earlier: float | None) -> None:
    assert integrated_of(told(measures), earlier) in {measures[-1], None}


@given(MEASURES, EARLIER)
def test_a_loudness_is_never_at_or_under_the_gate(measures: list[float], earlier: float | None) -> None:
    assert above_the_gate(integrated_of(told(measures), earlier))
