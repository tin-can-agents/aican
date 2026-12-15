from functools import reduce

from hypothesis import given
from hypothesis import strategies as st

from aican.features.standby.domain.standby import (
    AgentQuit,
    AgentsAtWork,
    Arrived,
    AwaitGrace,
    Command,
    Departed,
    EndConfirmed,
    Event,
    GraceLasted,
    HungUp,
    Phase,
    SessionStarted,
    SessionStopped,
    Sleep,
    Spoke,
    Standby,
    Step,
    TransportChanged,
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
    st.builds(EndConfirmed),
    st.builds(GraceLasted, ticket=st.integers(min_value=0, max_value=5)),
    st.builds(TransportChanged, tells_presence=st.booleans()),
)


def lived(events: list[Event], *, tells_presence: bool) -> Standby:
    return reduce(
        lambda state, event: step(state, event)[0], events, asleep(tells_presence=tells_presence, there=frozenset())
    )


def changed(events: list[Event], *, before: bool, after: bool) -> Step:
    return step(lived(events, tells_presence=before), TransportChanged(tells_presence=after))


def kinds(commands: tuple[Command, ...]) -> set[type[Command]]:
    return set(map(type, commands))


@given(events=st.lists(EVENTS, max_size=30), before=st.booleans(), after=st.booleans())
def test_a_change_of_transport_forgets_who_was_there(events: list[Event], *, before: bool, after: bool) -> None:
    assert changed(events, before=before, after=after)[0].there == frozenset()


@given(events=st.lists(EVENTS, max_size=30), before=st.booleans(), after=st.booleans())
def test_a_change_of_transport_takes_whether_the_new_one_tells_presence(
    events: list[Event], *, before: bool, after: bool
) -> None:
    assert changed(events, before=before, after=after)[0].tells_presence is after


@given(events=st.lists(EVENTS, max_size=30), before=st.booleans(), after=st.booleans())
def test_a_change_of_transport_keeps_the_phase(events: list[Event], *, before: bool, after: bool) -> None:
    assert changed(events, before=before, after=after)[0].phase is lived(events, tells_presence=before).phase


@given(events=st.lists(EVENTS, max_size=30), before=st.booleans(), after=st.booleans())
def test_a_change_of_transport_orders_at_most_a_grace_delay(events: list[Event], *, before: bool, after: bool) -> None:
    assert kinds(changed(events, before=before, after=after)[1]) <= {AwaitGrace}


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


@given(events=st.lists(EVENTS, max_size=30), speaker=SPEAKERS, turn=st.booleans())
def test_a_confirmed_end_always_leaves_the_bridge_asleep(events: list[Event], speaker: str, *, turn: bool) -> None:
    state = lived([*events, Arrived(speaker=speaker), TurnRuns(running=turn)], tells_presence=True)
    assert step(state, EndConfirmed())[0].phase is Phase.ASLEEP
