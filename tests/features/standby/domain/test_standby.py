from functools import reduce
from typing import Final

from aican.features.standby.domain.standby import (
    AgentQuit,
    AgentsAtWork,
    Arrived,
    AwaitGrace,
    Call,
    Command,
    Departed,
    EndConfirmed,
    Event,
    GraceLasted,
    HungUp,
    Leave,
    Phase,
    SessionStarted,
    SessionStopped,
    Sleep,
    Spoke,
    Standby,
    TurnRuns,
    Wake,
    asleep,
    step,
)

MARC: Final = Arrived(speaker="marc")
MARC_LEFT: Final = Departed(speaker="marc")
ANNA: Final = Arrived(speaker="anna")
CALLED_AGAIN: Final = (SessionStarted(), HungUp(), SessionStarted())


def _stepped(before: tuple[Standby, tuple[Command, ...]], event: Event) -> tuple[Standby, tuple[Command, ...]]:
    return step(before[0], event)


def last(*events: Event, tells_presence: bool = True) -> tuple[Command, ...]:
    nothing: tuple[Command, ...] = ()
    return reduce(_stepped, events, (asleep(tells_presence=tells_presence, there=frozenset()), nothing))[1]


def test_the_bridge_starts_asleep_with_nobody_there() -> None:
    assert asleep(tells_presence=True, there=frozenset()) == Standby(
        tells_presence=True,
        phase=Phase.ASLEEP,
        there=frozenset(),
        in_a_turn=False,
        agents=0,
        grace=None,
        next_ticket=0,
    )


def test_an_arrival_wakes_the_bridge() -> None:
    assert last(MARC) == (Wake(),)


def test_a_second_arrival_wakes_nothing_more() -> None:
    assert last(MARC, ANNA) == ()


def test_a_departure_while_asleep_does_nothing() -> None:
    assert last(MARC_LEFT) == ()


def test_the_last_to_leave_starts_the_grace_delay() -> None:
    assert last(MARC, MARC_LEFT) == (AwaitGrace(ticket=0),)


def test_the_grace_delay_waits_for_everyone_to_leave() -> None:
    assert last(MARC, ANNA, MARC_LEFT) == ()


def test_the_bridge_sleeps_once_the_grace_delay_has_lasted() -> None:
    assert last(MARC, MARC_LEFT, GraceLasted(ticket=0)) == (Sleep(),)


def test_a_bridge_that_slept_is_woken_again_by_an_arrival() -> None:
    assert last(MARC, MARC_LEFT, GraceLasted(ticket=0), MARC) == (Wake(),)


def test_a_session_started_after_sleeping_on_the_grace_delay_starts_a_new_one() -> None:
    assert last(MARC, MARC_LEFT, GraceLasted(ticket=0), SessionStarted()) == (Wake(), AwaitGrace(ticket=1))


def test_coming_back_within_the_grace_delay_changes_nothing() -> None:
    assert last(MARC, MARC_LEFT, MARC) == ()


def test_coming_back_within_the_grace_delay_keeps_the_bridge_awake() -> None:
    assert last(MARC, MARC_LEFT, MARC, GraceLasted(ticket=0)) == ()


def test_leaving_again_starts_another_grace_delay() -> None:
    assert last(MARC, MARC_LEFT, MARC, MARC_LEFT) == (AwaitGrace(ticket=1),)


def test_a_turn_under_way_puts_the_grace_delay_off() -> None:
    assert last(MARC, TurnRuns(running=True), MARC_LEFT) == ()


def test_the_grace_delay_starts_once_the_turn_is_over() -> None:
    assert last(MARC, TurnRuns(running=True), MARC_LEFT, TurnRuns(running=False)) == (AwaitGrace(ticket=0),)


def test_agents_at_work_put_the_grace_delay_off() -> None:
    assert last(MARC, AgentsAtWork(count=1), MARC_LEFT, TurnRuns(running=False)) == ()


def test_the_grace_delay_starts_once_no_agent_works() -> None:
    assert last(MARC, AgentsAtWork(count=1), MARC_LEFT, AgentsAtWork(count=0)) == (AwaitGrace(ticket=0),)


def test_work_that_starts_during_the_grace_delay_stops_it() -> None:
    assert last(MARC, MARC_LEFT, AgentsAtWork(count=1), GraceLasted(ticket=0)) == ()


def test_a_grace_delay_under_way_is_not_started_again() -> None:
    assert last(MARC, MARC_LEFT, TurnRuns(running=False)) == ()


def test_an_arrival_after_a_goodbye_is_a_new_call() -> None:
    assert last(MARC, HungUp(), AgentQuit(), MARC_LEFT, MARC) == (Call(),)


def test_someone_who_comes_while_the_agent_still_quits_is_a_new_call() -> None:
    assert last(MARC, HungUp(), ANNA) == (Call(),)


def test_a_call_taken_while_the_agent_quits_keeps_the_bridge_awake() -> None:
    assert last(*CALLED_AGAIN, AgentQuit(), tells_presence=False) == ()


def test_someone_who_stays_after_a_goodbye_keeps_the_bridge_awake() -> None:
    assert last(MARC, HungUp(), AgentQuit()) == ()


def test_the_grace_delay_starts_after_a_goodbye_once_nobody_is_there() -> None:
    assert last(MARC, HungUp(), AgentQuit(), MARC_LEFT) == (AwaitGrace(ticket=0),)


def test_the_work_of_an_agent_that_quit_no_longer_counts() -> None:
    work = (TurnRuns(running=True), AgentsAtWork(count=2))
    assert last(MARC, *work, MARC_LEFT, HungUp(), AgentQuit()) == (AwaitGrace(ticket=0),)


def test_a_session_started_wakes_the_bridge_for_a_grace_delay() -> None:
    assert last(SessionStarted(), tells_presence=False) == (Wake(), AwaitGrace(ticket=0))


def test_a_session_started_during_a_conversation_does_nothing() -> None:
    assert last(MARC, SessionStarted()) == ()


def test_a_session_started_after_a_goodbye_is_a_new_call() -> None:
    assert last(MARC, HungUp(), AgentQuit(), SessionStarted()) == (Call(),)


def test_a_session_stopped_leaves_the_conversation() -> None:
    assert last(MARC, SessionStopped()) == (Leave(),)


def test_a_session_stopped_while_asleep_does_nothing() -> None:
    assert last(SessionStopped()) == ()


def test_a_session_stopped_after_a_goodbye_does_nothing() -> None:
    assert last(MARC, HungUp(), SessionStopped()) == ()


def test_words_start_the_grace_delay_again() -> None:
    assert last(SessionStarted(), Spoke(), tells_presence=False) == (AwaitGrace(ticket=1),)


def test_words_said_make_the_delay_before_them_void() -> None:
    assert last(SessionStarted(), Spoke(), GraceLasted(ticket=0), tells_presence=False) == ()


def test_words_of_someone_there_start_no_grace_delay() -> None:
    assert last(MARC, Spoke()) == ()


def test_a_goodbye_puts_to_sleep_a_bridge_whose_transport_tells_no_presence() -> None:
    assert last(SessionStarted(), HungUp(), AgentQuit(), tells_presence=False) == (Sleep(),)


def test_someone_announced_again_after_a_goodbye_is_no_new_call() -> None:
    assert last(MARC, HungUp(), MARC) == ()


def test_a_goodbye_ends_the_turn_under_way() -> None:
    assert (
        step(step(asleep(tells_presence=True, there=frozenset()), TurnRuns(running=True))[0], HungUp())[0].in_a_turn
        is False
    )


def test_a_confirmed_end_makes_the_grace_delay_under_way_void() -> None:
    assert last(MARC, MARC_LEFT, EndConfirmed(), GraceLasted(ticket=0)) == ()


def test_a_confirmed_end_after_a_goodbye_still_puts_the_bridge_to_sleep() -> None:
    assert last(MARC, HungUp(), EndConfirmed()) == (Sleep(),)


def test_a_bridge_asleep_after_a_confirmed_end_is_woken_by_a_session_started() -> None:
    assert last(MARC, EndConfirmed(), SessionStarted()) == (Wake(),)
