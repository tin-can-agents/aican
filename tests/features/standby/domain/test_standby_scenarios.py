from functools import reduce

from pytest_bdd import given, parsers, scenarios, then, when

from aican.features.standby.domain.standby import (
    AgentQuit,
    Arrived,
    AwaitGrace,
    Command,
    Departed,
    EndConfirmed,
    Event,
    GraceLasted,
    HungUp,
    SessionStarted,
    Sleep,
    Standby,
    Step,
    TransportChanged,
    TurnRuns,
    Wake,
    asleep,
    step,
)

scenarios("standby.feature")

TELLING = {"tells presence": True, "tells no presence": False}


def _stepped(before: Step, event: Event) -> Step:
    return step(before[0], event)


def _lived(state: Standby, *events: Event) -> Step:
    nothing: tuple[Command, ...] = ()
    return reduce(_stepped, events, (state, nothing))


@given(
    parsers.parse("the bridge talks with {speaker} on a transport that {telling}"),
    target_fixture="stepped",
)
def _talking(speaker: str, telling: str) -> Step:
    return _lived(asleep(tells_presence=TELLING[telling], there=frozenset()), Arrived(speaker=speaker))


@given(parsers.parse("the bridge sleeps on a transport that {telling}"), target_fixture="stepped")
def _sleeping(telling: str) -> Step:
    return _lived(asleep(tells_presence=TELLING[telling], there=frozenset()))


@given(parsers.parse("a session started on a transport that {telling}"), target_fixture="stepped")
def _session(telling: str) -> Step:
    return _lived(asleep(tells_presence=TELLING[telling], there=frozenset()), SessionStarted())


@given("a turn runs", target_fixture="stepped")
def _turn(stepped: Step) -> Step:
    return _lived(stepped[0], TurnRuns(running=True))


@given(parsers.parse("{speaker} leaves"), target_fixture="stepped")
@when(parsers.parse("{speaker} leaves"), target_fixture="stepped")
def _leaves(stepped: Step, speaker: str) -> Step:
    return _lived(stepped[0], Departed(speaker=speaker))


@when(parsers.parse("the transport changes for one that {telling}"), target_fixture="stepped")
def _changed(stepped: Step, telling: str) -> Step:
    return _lived(stepped[0], TransportChanged(tells_presence=TELLING[telling]))


@when(parsers.parse("{speaker} arrives"), target_fixture="stepped")
def _arrives(stepped: Step, speaker: str) -> Step:
    return _lived(stepped[0], Arrived(speaker=speaker))


@when("the conversation ends", target_fixture="stepped")
def _ends(stepped: Step) -> Step:
    return _lived(stepped[0], HungUp(), AgentQuit())


@when("the speaker confirms the end of the session", target_fixture="stepped")
def _confirmed(stepped: Step) -> Step:
    return _lived(stepped[0], EndConfirmed())


@when("the agent quits", target_fixture="stepped")
def _quits(stepped: Step) -> Step:
    return _lived(stepped[0], AgentQuit())


@when("the grace delay lasts", target_fixture="stepped")
def _lasts(stepped: Step) -> Step:
    return _lived(stepped[0], GraceLasted(ticket=0))


@then("the grace delay starts")
def _grace_starts(stepped: Step) -> None:
    assert stepped[1] == (AwaitGrace(ticket=0),)


@then("nothing is ordered")
def _nothing(stepped: Step) -> None:
    assert stepped[1] == ()


@then("no grace delay is awaited")
def _no_grace(stepped: Step) -> None:
    assert stepped[0].grace is None


@then("the bridge sleeps")
def _sleeps(stepped: Step) -> None:
    assert stepped[1] == (Sleep(),)


@then("the bridge wakes")
def _wakes(stepped: Step) -> None:
    assert stepped[1] == (Wake(),)
