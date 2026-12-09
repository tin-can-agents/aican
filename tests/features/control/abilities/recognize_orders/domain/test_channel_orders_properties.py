from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.recognize_orders.domain.channel_orders import aimed_on_channel
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Command, OnChannel, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import Aimed
from aican.features.control.domain.action import DbusMethod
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


TOOLS: Final = tuple(ToolCommands(alias=alias, commands=commands(alias)) for alias in ALIASES)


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
