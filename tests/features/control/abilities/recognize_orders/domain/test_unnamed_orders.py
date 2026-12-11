from dataclasses import replace
from typing import Final

from aican.features.control.abilities.recognize_orders.domain import unnamed_orders
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Order, Unnamed, Unrunnable
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.undoing import on_instance
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import Aimed, Unaimed
from aican.features.control.domain.running import Running
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    PLAYER,
    STANDARDS,
    call,
    command,
    player,
    volume,
    volume_read,
)
from tests.features.control.abilities.recognize_orders.domain.test_standards import order as named

ONE: Final = "org.example.Media.one"
TWO: Final = "org.example.Media.two"


def with_a_volume(tool: ToolCommands) -> ToolCommands:
    return replace(tool, commands=(*tool.commands, volume(), volume_read()))


TOOLS: Final = (
    with_a_volume(player("One", "Pause", "Play", "Next", "Previous")),
    with_a_volume(player("Two", "Pause", "Play")),
)
PAUSE: Final = Unnamed(intent="HassMediaPause", slots=())
RESUME: Final = Unnamed(intent="HassMediaUnpause", slots=())
NEXT: Final = Unnamed(intent="HassMediaNext", slots=())
LOUDER: Final = Unnamed(intent="HassSetVolume", slots=(("volume_level", 40.0),))
STOP: Final = Unnamed(intent="stop", slots=())
NOTHING: Final = frozenset[str]()


def running(alias: str, name: str, *, active: bool, rank: int | None, main: bool = True) -> Running:
    return Running(alias=alias, name=name, active=active, rank=rank, main=main)


def on(order: Order, name: str) -> Order:
    return replace(order, call=replace(order.call, instance=name), undo=on_instance(order.undo, name))


def order(alias: str, name: str, member: str) -> Order:
    return on(named(alias, command(f"{PLAYER}.{member}")), name)


def aimed(
    unnamed: Unnamed, running: tuple[Running, ...], paused: frozenset[str], tools: tuple[ToolCommands, ...]
) -> Aimed | Unaimed:
    return unnamed_orders.aimed(unnamed, running, paused, Repertoire(tools=tools, standards=STANDARDS))


def remembered(unnamed: Unnamed, paused: frozenset[str], done: frozenset[str]) -> frozenset[str]:
    return unnamed_orders.remembered(unnamed, paused, done, STANDARDS)


def remembered_named(member: str, running: tuple[Running, ...], paused: frozenset[str]) -> frozenset[str]:
    return unnamed_orders.remembered_named(named("One", command(f"{PLAYER}.{member}")), running, paused, STANDARDS)


ONE_PLAYING: Final = running("One", ONE, active=True, rank=None)
TWO_PLAYING: Final = running("Two", TWO, active=True, rank=None)
ONE_PAUSED: Final = running("One", ONE, active=False, rank=None)
TWO_PAUSED: Final = running("Two", TWO, active=False, rank=None)


def test_a_pause_reaches_every_active_tool() -> None:
    assert aimed(PAUSE, (ONE_PLAYING, TWO_PLAYING), NOTHING, TOOLS) == Aimed(
        orders=(order("One", ONE, "Pause"), order("Two", TWO, "Pause")), refusals=()
    )


def test_a_pause_leaves_a_tool_that_is_not_active() -> None:
    assert aimed(PAUSE, (ONE_PAUSED, TWO_PLAYING), NOTHING, TOOLS) == Aimed(
        orders=(order("Two", TWO, "Pause"),), refusals=()
    )


def test_a_pause_with_nothing_active_reaches_no_tool() -> None:
    assert aimed(PAUSE, (ONE_PAUSED,), NOTHING, TOOLS) == Unaimed(intent="HassMediaPause", reason="no tool is active")


def test_an_order_reaches_an_instance_under_its_own_name() -> None:
    instance = running("One", f"{ONE}.instance42", active=True, rank=None)
    assert aimed(PAUSE, (instance,), NOTHING, TOOLS) == Aimed(
        orders=(order("One", f"{ONE}.instance42", "Pause"),), refusals=()
    )


def test_an_active_tool_without_the_accepted_command_is_refused() -> None:
    assert aimed(NEXT, (TWO_PLAYING,), NOTHING, TOOLS) == Aimed(
        orders=(),
        refusals=(
            Unrunnable(alias="Two", intent="HassMediaNext", reason=f"Two has no accepted command {PLAYER}.Next"),
        ),
    )


def test_a_resume_reaches_only_the_tools_the_bridge_paused() -> None:
    assert aimed(RESUME, (ONE_PAUSED, TWO_PAUSED), frozenset({TWO}), TOOLS) == Aimed(
        orders=(order("Two", TWO, "Play"),), refusals=()
    )


def test_a_resume_leaves_a_tool_that_plays_again() -> None:
    assert aimed(RESUME, (ONE_PLAYING,), frozenset({ONE}), TOOLS) == Unaimed(
        intent="HassMediaUnpause", reason="the bridge paused no tool that is still paused"
    )


def test_a_resume_after_no_pause_reaches_no_tool() -> None:
    assert aimed(RESUME, (ONE_PAUSED,), NOTHING, TOOLS) == Unaimed(
        intent="HassMediaUnpause", reason="the bridge paused no tool that is still paused"
    )


def test_next_reaches_the_only_active_tool() -> None:
    assert aimed(NEXT, (ONE_PLAYING, TWO_PAUSED), NOTHING, TOOLS) == Aimed(
        orders=(order("One", ONE, "Next"),), refusals=()
    )


def test_next_reaches_the_tool_that_became_active_last() -> None:
    first = running("Two", TWO, active=True, rank=1)
    last = running("One", ONE, active=True, rank=2)
    assert aimed(NEXT, (last, first), NOTHING, TOOLS) == Aimed(orders=(order("One", ONE, "Next"),), refusals=())


def test_next_prefers_a_tool_that_became_active_while_watched() -> None:
    watched = running("One", ONE, active=True, rank=3)
    assert aimed(NEXT, (TWO_PLAYING, watched), NOTHING, TOOLS) == Aimed(
        orders=(order("One", ONE, "Next"),), refusals=()
    )


def test_next_is_ambiguous_between_tools_active_before_the_watch() -> None:
    assert aimed(NEXT, (ONE_PLAYING, TWO_PLAYING), NOTHING, TOOLS) == Unaimed(
        intent="HassMediaNext", reason="several tools are active, none started since the bridge watches: One, Two"
    )


def test_next_with_nothing_active_reaches_no_tool() -> None:
    assert aimed(NEXT, (ONE_PAUSED,), NOTHING, TOOLS) == Unaimed(intent="HassMediaNext", reason="no tool is active")


def test_the_volume_reaches_the_latest_active_tool_with_its_level() -> None:
    write = call(volume(), {"value": 0.4}, TWO)
    assert aimed(LOUDER, (TWO_PLAYING,), NOTHING, TOOLS) == Aimed(
        orders=(replace(order("Two", TWO, "Volume.Set"), call=write),), refusals=()
    )


def test_an_order_that_needs_a_name_reaches_no_tool() -> None:
    assert aimed(STOP, (ONE_PLAYING,), NOTHING, TOOLS) == Unaimed(
        intent="stop", reason="this order needs the name of a tool"
    )


def test_an_intent_outside_the_standards_needs_a_name() -> None:
    unknown = replace(PAUSE, intent="HassTurnOff")
    assert aimed(unknown, (ONE_PLAYING,), NOTHING, TOOLS) == Unaimed(
        intent="HassTurnOff", reason="this order needs the name of a tool"
    )


def test_the_bridge_remembers_the_tools_it_paused() -> None:
    assert remembered(PAUSE, frozenset({ONE}), frozenset({TWO})) == {ONE, TWO}


def test_the_bridge_forgets_the_tools_it_resumed() -> None:
    assert remembered(RESUME, frozenset({ONE, TWO}), frozenset({TWO})) == {ONE}


def test_other_orders_change_nothing_the_bridge_remembers() -> None:
    assert remembered(NEXT, frozenset({ONE}), frozenset({TWO})) == {ONE}


ONE_INSTANCE: Final = f"{ONE}.instance2"
ONE_INSTANCE_PLAYING: Final = running("One", ONE_INSTANCE, active=True, rank=None)
ONE_INSTANCE_PAUSED: Final = running("One", ONE_INSTANCE, active=False, rank=None)
ONE_INSTANCE_BESIDE: Final = running("One", ONE_INSTANCE, active=False, rank=None, main=False)


def test_the_bridge_remembers_a_tool_it_paused_by_name() -> None:
    assert remembered_named("Pause", (ONE_PLAYING, TWO_PLAYING), NOTHING) == {ONE}


def test_the_bridge_remembers_the_instance_of_a_tool_it_paused_by_name() -> None:
    assert remembered_named("Pause", (ONE_INSTANCE_PLAYING,), NOTHING) == {ONE_INSTANCE}


def test_the_bridge_remembers_only_the_name_it_paused_when_another_instance_runs_too() -> None:
    assert remembered_named("Pause", (ONE_PLAYING, ONE_INSTANCE_BESIDE), NOTHING) == {ONE}


def test_the_bridge_forgets_a_tool_it_played_by_name() -> None:
    assert remembered_named("Play", (ONE_INSTANCE_PAUSED, TWO_PAUSED), frozenset({ONE_INSTANCE, TWO})) == {TWO}


def test_the_bridge_leaves_another_tool_out_of_what_it_paused_by_name() -> None:
    other = running("Other", TWO, active=True, rank=None)
    assert remembered_named("Pause", (other,), NOTHING) == NOTHING


def test_other_named_orders_change_nothing_the_bridge_remembers() -> None:
    assert remembered_named("Next", (ONE_PLAYING,), frozenset({TWO})) == {TWO}


def test_a_named_order_outside_the_standard_intents_changes_nothing_the_bridge_remembers() -> None:
    assert remembered_named("PlayPause", (ONE_PLAYING,), frozenset({TWO})) == {TWO}


def test_a_pause_does_not_run_on_a_tool_whose_pause_is_not_auto() -> None:
    tools = (replace(TOOLS[0], auto={f"{PLAYER}.Pause": False}), TOOLS[1])
    assert aimed(PAUSE, (ONE_PLAYING, TWO_PLAYING), NOTHING, tools) == Aimed(
        orders=(order("Two", TWO, "Pause"),),
        refusals=(
            Unrunnable(alias="One", intent="HassMediaPause", reason=f"One does not run {PLAYER}.Pause directly"),
        ),
    )


def test_a_pause_without_a_name_leaves_a_tool_that_cannot_undo_it() -> None:
    tools = (replace(TOOLS[0], auto={f"{PLAYER}.Play": False}), TOOLS[1])
    assert aimed(PAUSE, (ONE_PLAYING, TWO_PLAYING), NOTHING, tools) == Aimed(
        orders=(order("Two", TWO, "Pause"),),
        refusals=(
            Unrunnable(
                alias="One",
                intent="HassMediaPause",
                reason=f"{PLAYER}.Pause cannot be undone, so it needs the name of the tool",
            ),
        ),
    )
