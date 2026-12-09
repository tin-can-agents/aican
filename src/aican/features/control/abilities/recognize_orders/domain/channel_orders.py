from typing import TYPE_CHECKING

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Aim,
    OnChannel,
    ToolCommands,
    Unnamed,
    standard_order,
)
from aican.features.control.abilities.recognize_orders.domain.hushes import on_channel
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import (
    Aimed,
    Unaimed,
    aimed_as,
    remembered_as,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican.features.control.domain.running import Running


def channel_aim(intent: str) -> Aim:
    order = standard_order(intent)
    aim = Aim.NAMED if order is None else order.aim
    return Aim.EVERY_ACTIVE if aim is Aim.NAMED else aim


def aimed_on_channel(
    order: OnChannel,
    running: tuple[Running, ...],
    paused: frozenset[str],
    tools: tuple[ToolCommands, ...],
    channels: Mapping[str, frozenset[str]],
) -> Aimed | Unaimed:
    aliases = channels.get(order.channel, frozenset())
    if not aliases:
        return Unaimed(intent=order.intent, reason=f"no tool is declared on the {order.channel} channel")
    unnamed = Unnamed(intent=order.intent, slots=order.slots)
    return aimed_as(unnamed, channel_aim(order.intent), on_channel(running, aliases), paused, tools)


def remembered_on_channel(order: OnChannel, paused: frozenset[str], done: frozenset[str]) -> frozenset[str]:
    return remembered_as(channel_aim(order.intent), paused, done)
