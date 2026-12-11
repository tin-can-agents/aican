from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from aican.features.standby.domain.standby import (
    AgentQuit,
    AgentsAtWork,
    Arrived,
    Departed,
    Event,
    GraceLasted,
    HungUp,
    Phase,
    SessionStarted,
    SessionStopped,
    Sleep,
    Spoke,
    Standby,
    TurnRuns,
    asleep,
    step,
)

SPEAKERS = st.sampled_from(("marc", "anna"))
EVENTS: st.SearchStrategy[Event] = st.one_of(
    st.builds(Arrived, speaker=SPEAKERS),
    st.builds(Departed, speaker=SPEAKERS),
    st.builds(SessionStarted),
    st.builds(SessionStopped),
    st.builds(Spoke),
    st.builds(TurnRuns, running=st.booleans()),
    st.builds(AgentsAtWork, count=st.integers(min_value=0, max_value=3)),
    st.builds(HungUp),
    st.builds(AgentQuit),
    st.builds(GraceLasted, ticket=st.integers(min_value=0, max_value=5)),
)


def lived(events: list[Event], *, tells_presence: bool) -> Standby:
    return reduce(lambda state, event: step(state, event)[0], events, asleep(tells_presence=tells_presence))


@given(st.lists(EVENTS, max_size=30), st.integers(min_value=0, max_value=5))
def test_the_bridge_never_falls_asleep_by_itself_while_someone_is_there_or_work_runs(
    events: list[Event], ticket: int
) -> None:
    state = lived([*events, Arrived(speaker="guest")], tells_presence=True)
    assert Sleep() not in step(state, GraceLasted(ticket=ticket))[1]


@given(events=st.lists(EVENTS, max_size=30), tells_presence=st.booleans())
def test_a_sleeping_bridge_awaits_no_grace_delay(events: list[Event], *, tells_presence: bool) -> None:
    state = lived(events, tells_presence=tells_presence)
    assert state.phase is not Phase.ASLEEP or state.grace is None


@given(st.lists(EVENTS, max_size=30), SPEAKERS)
def test_an_arrival_always_leaves_the_bridge_in_conversation(events: list[Event], speaker: str) -> None:
    state = lived([*events, Departed(speaker=speaker)], tells_presence=True)
    assert step(state, Arrived(speaker=speaker))[0].phase is Phase.IN_CONVERSATION
