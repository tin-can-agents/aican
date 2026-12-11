from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.direct_orders import Unnamed
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import (
    Aimed,
    aimed,
    remembered,
    remembered_named,
)
from aican.features.control.domain.running import Running
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    PLAYER,
    STANDARDS,
    command,
    order,
    player,
)

NAMES: Final = ("org.example.Media.one", "org.example.Media.one.instance2", "org.example.Media.two")
MEMBERS: Final = ("Pause", "Play", "Next", "Previous")
REPERTOIRE: Final = Repertoire(tools=(player("One", *MEMBERS), player("Two", *MEMBERS)), standards=STANDARDS)
RUNNING = st.lists(
    st.builds(
        Running,
        alias=st.sampled_from(["One", "Two"]),
        name=st.sampled_from(NAMES),
        active=st.booleans(),
        rank=st.none() | st.integers(min_value=1, max_value=5),
        main=st.booleans(),
    ),
    unique_by=lambda each: each.name,
).map(tuple)
ORDERS = st.sampled_from(["HassMediaPause", "HassMediaUnpause", "HassMediaNext", "HassMediaPrevious"]).map(
    lambda intent: Unnamed(intent=intent, slots=())
)
PAUSED = st.frozensets(st.sampled_from(NAMES))


def instances(unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str]) -> set[str]:
    aim = aimed(unnamed, running, paused, REPERTOIRE)
    return {order.call.instance or "" for order in aim.orders} if isinstance(aim, Aimed) else set()


@given(ORDERS, RUNNING, PAUSED)
def test_an_unnamed_order_reaches_only_running_names(
    unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str]
) -> None:
    assert instances(unnamed, running, paused) <= {each.name for each in running}


@given(RUNNING, PAUSED)
def test_a_pause_never_reaches_a_tool_that_is_not_active(running: tuple[Running, ...], paused: frozenset[str]) -> None:
    pause = Unnamed(intent="HassMediaPause", slots=())
    assert instances(pause, running, paused) <= {each.name for each in running if each.active}


@given(RUNNING, PAUSED)
def test_a_resume_reaches_only_what_the_bridge_paused(running: tuple[Running, ...], paused: frozenset[str]) -> None:
    assert instances(Unnamed(intent="HassMediaUnpause", slots=()), running, paused) <= paused


@given(PAUSED, PAUSED)
def test_what_was_paused_then_resumed_is_forgotten(paused: frozenset[str], done: frozenset[str]) -> None:
    pause, resume = Unnamed(intent="HassMediaPause", slots=()), Unnamed(intent="HassMediaUnpause", slots=())
    assert not remembered(resume, remembered(pause, paused, done, STANDARDS), done, STANDARDS) & done


NAMED_PAUSE: Final = order("One", command(f"{PLAYER}.Pause"))


@given(RUNNING, PAUSED)
def test_a_pause_by_name_remembers_only_what_it_reached_of_its_tool(
    running: tuple[Running, ...], paused: frozenset[str]
) -> None:
    reached = {each.name for each in running if each.alias == "One" and each.main}
    assert remembered_named(NAMED_PAUSE, running, paused, STANDARDS) == paused | reached
