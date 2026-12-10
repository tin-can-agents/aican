from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.channel_orders import aimed_on_channel
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Command, OnChannel, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import Aimed, Unaimed
from aican.features.control.domain.action import DbusMethod, DbusProperty
from aican.features.control.domain.calls import PropertyWrite
from aican.features.control.domain.running import Running

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
ALIASES: Final = ("One", "Two", "Three")
CHANNELS: Final = {"programs": frozenset({"One", "Two"}), "alarm": frozenset({"Three"})}
NO_SLOTS: tuple[tuple[str, float], ...] = ()


def commands(alias: str) -> tuple[Command, ...]:
    return tuple(
        Command(
            name=f"{PLAYER}.{member}",
            title=member,
            action=DbusMethod(destination=alias, path="/", interface=PLAYER, member=member, signature="", returns=""),
        )
        for member in ("Pause", "Play", "Next", "Stop")
    )


TOOLS: Final = tuple(
    ToolCommands(alias=alias, commands=commands(alias), declared_direct=frozenset(), removed_direct=frozenset())
    for alias in ALIASES
)


def running_of(active: frozenset[str]) -> tuple[Running, ...]:
    return tuple(Running(alias=alias, name=alias, active=alias in active, rank=None) for alias in ALIASES)


RUNNING: Final = st.frozensets(st.sampled_from(ALIASES)).map(running_of)
ORDERS: Final = st.builds(
    OnChannel,
    intent=st.sampled_from(["HassMediaPause", "HassMediaUnpause", "HassMediaNext", "stop"]),
    channel=st.sampled_from(["programs", "alarm", "notification"]),
    slots=st.just(NO_SLOTS),
)


def reached(aimed: object) -> frozenset[str]:
    return frozenset(each.alias for each in aimed.orders) if isinstance(aimed, Aimed) else frozenset()


@given(order=ORDERS, running=RUNNING, paused=st.frozensets(st.sampled_from(ALIASES)))
def test_an_order_aimed_at_a_channel_reaches_only_tools_of_that_channel(
    *, order: OnChannel, running: tuple[Running, ...], paused: frozenset[str]
) -> None:
    assert reached(aimed_on_channel(order, running, paused, TOOLS, CHANNELS)) <= CHANNELS.get(
        order.channel, frozenset()
    )


UNDECLARED: Final = st.builds(
    OnChannel,
    intent=st.sampled_from(["HassMediaPause", "HassMediaUnpause", "HassMediaNext", "stop", "HassSetVolume"]),
    channel=st.text().filter(lambda channel: channel not in CHANNELS),
    slots=st.just(NO_SLOTS),
)


@given(order=UNDECLARED, running=RUNNING)
def test_an_order_aimed_at_a_channel_no_tool_is_declared_on_says_which_order_reached_nothing(
    *, order: OnChannel, running: tuple[Running, ...]
) -> None:
    assert aimed_on_channel(order, running, frozenset(), TOOLS, CHANNELS) == Unaimed(
        intent=order.intent, reason=f"no tool is declared on the {order.channel} channel"
    )


VOLUME: Final = DbusProperty(
    destination="Two", path="/", interface=PLAYER, property="Volume", signature="d", operation="set"
)
LOUDNESS: Final = (
    ToolCommands(
        alias="Two",
        commands=(Command(name=f"{PLAYER}.Volume.Set", title="Volume", action=VOLUME),),
        declared_direct=frozenset(),
        removed_direct=frozenset(),
    ),
)


def written(aimed: object) -> tuple[object, ...]:
    return (
        tuple(each.call.value for each in aimed.orders if isinstance(each.call, PropertyWrite))
        if isinstance(aimed, Aimed)
        else ()
    )


@given(level=st.integers(min_value=0, max_value=100))
def test_a_volume_aimed_at_a_channel_sets_the_level_heard(*, level: int) -> None:
    order = OnChannel(intent="HassSetVolume", channel="programs", slots=(("volume_level", float(level)),))
    assert written(aimed_on_channel(order, running_of(frozenset({"Two"})), frozenset(), LOUDNESS, CHANNELS)) == (
        level * 0.01,
    )
