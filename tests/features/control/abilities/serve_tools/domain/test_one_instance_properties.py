from hypothesis import example, given
from hypothesis import strategies as st

from aican.features.control.abilities.serve_tools.domain.one_instance import Presence, Step, next_step, told
from aican.features.control.domain.ports import Done, Failed

STRAYS = st.lists(st.text(min_size=1), max_size=3).map(tuple[str, ...])
PRESENCES = st.builds(Presence, name=st.text(), running=st.booleans(), strays=STRAYS)
TARGETS = st.lists(st.text(), max_size=3).map(tuple[str, ...])
OUTCOMES = st.one_of(
    st.builds(Done, value=st.none() | st.text()),
    st.builds(Failed, reason=st.text()),
)


@given(PRESENCES, TARGETS)
def test_a_tool_is_launched_exactly_when_it_does_not_run(presence: Presence, targets: tuple[str, ...]) -> None:
    assert (next_step(presence, targets) is Step.LAUNCH) == (not presence.running)


@given(OUTCOMES, STRAYS)
def test_strays_never_change_a_success_into_a_failure(outcome: Done | Failed, strays: tuple[str, ...]) -> None:
    assert type(told(outcome, strays)) is type(outcome)


def words_of(outcome: Done | Failed) -> str:
    return outcome.reason if isinstance(outcome, Failed) else str(outcome.value)


@given(OUTCOMES, STRAYS)
@example(Done(value=None), ("0'", '"'))
def test_every_stray_is_told(outcome: Done | Failed, strays: tuple[str, ...]) -> None:
    said = words_of(told(outcome, strays))
    assert all(stray in said for stray in strays)
