from collections.abc import Mapping
from dataclasses import replace
from typing import Final

from aican.features.control.abilities.recognize_orders.domain.direct_orders import Order
from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.standards import (
    Aim,
    Found,
    Level,
    RestoredFrom,
    Standard,
    StandardOrder,
    UndoneBy,
    aim_of,
    asked_by,
    domains_of,
    running,
    standard_domains,
    standard_intent,
)
from aican.features.control.abilities.recognize_orders.domain.undoing import Inverse, Restoring, Undo
from aican.features.control.domain.calls import Call

ROOT: Final = "org.example.Media"
PLAYER: Final = f"{ROOT}.Player"
NO_PARAMETER: Final[Mapping[str, object]] = {"type": "object", "properties": {}}
ONE_VALUE: Final[Mapping[str, object]] = {"type": "object", "required": ["value"]}
NEXT: Final = StandardOrder(
    intent="HassMediaNext",
    command="Next",
    undoing=UndoneBy(command=f"{PLAYER}.Previous"),
    direct=True,
    level=None,
    aim=Aim.LATEST_ACTIVE,
)
VOLUME: Final = replace(
    NEXT,
    intent="HassSetVolume",
    command="Volume.Set",
    undoing=RestoredFrom(command=f"{PLAYER}.Volume.Get", parameter="value"),
    level=Level(slot="volume_level", scale=0.01, parameter="value"),
)
STANDARDS: Final = (
    Standard(
        prefix=PLAYER,
        domain="media_player",
        orders=(
            replace(
                NEXT,
                intent="HassMediaPause",
                command="Pause",
                undoing=UndoneBy(command=f"{PLAYER}.Play"),
                aim=Aim.EVERY_ACTIVE,
            ),
            replace(
                NEXT,
                intent="HassMediaUnpause",
                command="Play",
                undoing=UndoneBy(command=f"{PLAYER}.Pause"),
                aim=Aim.PAUSED_BY_THE_BRIDGE,
            ),
            replace(
                NEXT,
                intent=None,
                command="PlayPause",
                undoing=UndoneBy(command=f"{PLAYER}.PlayPause"),
                aim=Aim.NAMED,
            ),
            NEXT,
            replace(NEXT, intent="HassMediaPrevious", command="Previous", undoing=UndoneBy(command=f"{PLAYER}.Next")),
            VOLUME,
            replace(NEXT, intent="stop", command="Stop", undoing=None, aim=Aim.NAMED),
        ),
    ),
    Standard(
        prefix=ROOT,
        domain="media_player",
        orders=(replace(NEXT, intent="quit", command="Quit", undoing=None, direct=False, aim=Aim.NAMED),),
    ),
)


def command(name: str, parameters: Mapping[str, object] = NO_PARAMETER, *, orderable: bool = True) -> Command:
    return Command(
        name=name,
        title=name.removesuffix(".Set").rpartition(".")[2],
        action={"runs": name},
        parameters=parameters,
        orderable=orderable,
    )


def volume() -> Command:
    return command(f"{PLAYER}.Volume.Set", ONE_VALUE)


def volume_read() -> Command:
    return command(f"{PLAYER}.Volume.Get", orderable=False)


def player(alias: str, *members: str) -> ToolCommands:
    return ToolCommands(
        alias=alias, commands=tuple(command(f"{PLAYER}.{member}") for member in members), auto={}, undo={}
    )


def call(of: Command, arguments: Mapping[str, object] | None = None, instance: str | None = None) -> Call:
    return Call(action=of.action, parameters=of.parameters, arguments=arguments or {}, instance=instance)


def undone_by(member: str) -> Inverse:
    return Inverse(call=call(command(f"{PLAYER}.{member}")))


RESTORED: Final = Restoring(reading=call(volume_read()), writing=call(volume()), parameter="value")
UNDONE: Final[Mapping[str, Undo]] = {
    f"{PLAYER}.Pause": undone_by("Play"),
    f"{PLAYER}.Play": undone_by("Pause"),
    f"{PLAYER}.PlayPause": undone_by("PlayPause"),
    f"{PLAYER}.Next": undone_by("Previous"),
    f"{PLAYER}.Previous": undone_by("Next"),
    f"{PLAYER}.Volume.Set": RESTORED,
}


def order(alias: str, of: Command) -> Order:
    return Order(alias=alias, command=of.name, call=call(of), undo=UNDONE.get(of.name))


def test_an_intent_asks_for_the_command_of_its_standard() -> None:
    assert asked_by(STANDARDS, "HassMediaNext") == Found(command=f"{PLAYER}.Next", order=NEXT)


def test_an_intent_outside_the_standards_asks_for_nothing() -> None:
    assert asked_by(STANDARDS, "HassTurnOff") is None


def test_a_command_of_a_standard_runs_its_order() -> None:
    assert running(STANDARDS, f"{PLAYER}.Volume.Set") == VOLUME


def test_a_command_outside_every_standard_runs_no_order() -> None:
    assert running(STANDARDS, "org.example.Clock.Ring") is None


def test_a_command_of_a_standard_is_the_order_of_its_intent() -> None:
    assert standard_intent(STANDARDS, f"{PLAYER}.Pause") == "HassMediaPause"


def test_a_command_of_a_standard_without_an_intent_is_of_no_known_order() -> None:
    assert standard_intent(STANDARDS, f"{PLAYER}.PlayPause") is None


def test_a_command_outside_every_standard_is_of_no_known_order() -> None:
    assert standard_intent(STANDARDS, "org.example.Clock.Ring") is None


def test_an_intent_aims_as_its_standard_says() -> None:
    assert aim_of(STANDARDS, "HassMediaPause") is Aim.EVERY_ACTIVE


def test_an_intent_outside_the_standards_needs_a_name() -> None:
    assert aim_of(STANDARDS, "HassTurnOff") is Aim.NAMED


def test_an_order_of_no_intent_needs_a_name() -> None:
    assert aim_of(STANDARDS, None) is Aim.NAMED


def test_an_order_of_no_intent_needs_a_name_whatever_a_standard_without_one_aims_at() -> None:
    standard = replace(STANDARDS[0], orders=(replace(NEXT, intent=None),))
    assert aim_of((standard,), None) is Aim.NAMED


def test_a_tool_is_in_the_domain_of_the_standards_its_commands_follow() -> None:
    assert domains_of(STANDARDS, (f"{PLAYER}.Seek", f"{ROOT}.Raise")) == ("media_player",)


def test_a_tool_that_follows_no_standard_is_in_no_domain() -> None:
    assert domains_of(STANDARDS, ("org.example.Clock.Ring", "launch")) == ()


def test_each_intent_is_in_the_domain_of_its_standard() -> None:
    assert standard_domains(STANDARDS) == dict.fromkeys(
        (
            "HassMediaPause",
            "HassMediaUnpause",
            "HassMediaNext",
            "HassMediaPrevious",
            "HassSetVolume",
            "stop",
            "quit",
        ),
        "media_player",
    )
