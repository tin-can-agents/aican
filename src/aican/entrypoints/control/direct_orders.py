import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.entrypoints.control.orders import Calling, Players
from aican.entrypoints.control.orders import Recognizing as RecognizingOrders
from aican.entrypoints.control.tools import accepted_tools, declared_tools, stale_sheet_warning, stale_sheets
from aican.entrypoints.speaking.tool_sound import channel_aliases
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    RESUME,
    LimitReached,
    NotAnOrder,
    OnChannel,
    Order,
    Resume,
    Unnamed,
    Unrunnable,
)
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.domain.ports import Done, Failed
from aican.features.conversation.domain.turn_taking import OrderDone

if TYPE_CHECKING:
    from aican.configuration.settings import Settings
    from aican.entrypoints.control.local import Local
    from aican.entrypoints.running import Running
    from aican.entrypoints.speaking.mixing import Levels
    from aican.features.control.abilities.recognize_orders.domain.ports import Resuming
    from aican.features.control.abilities.recognize_orders.domain.repertoire import ToolCommands

logger = logging.getLogger(__name__)


def _report_sheets(tools: tuple[ToolCommands, ...], settings: Settings) -> None:
    declared = declared_tools(settings)
    accepted = {tool.alias for tool in accepted_tools(settings.command_sheets, declared)}
    logger.info("direct orders: %d tools with %d accepted commands", len(tools), sum(len(t.commands) for t in tools))
    for tool in tools:
        if tool.alias in accepted:
            logger.info("direct orders: %s serves %d commands", tool.alias, len(tool.commands))
    for stale in stale_sheets(settings.command_sheets, declared):
        logger.warning("%s", stale_sheet_warning(stale))


@dataclass(frozen=True, slots=True)
class GrammarCloseness:
    running: Running

    def __call__(self) -> float:
        return self.running.settings.grammar.closeness


def direct_orders_of(
    local: Local, settings: Settings, levels: Levels, resuming: Resuming, running: Running
) -> DirectOrders:
    _report_sheets(local.repertoire.tools, settings)
    return DirectOrders(
        grammar=RecognizingOrders(switch=local.grammar),
        repertoire=local.repertoire,
        calls=Calling(local.calls),
        players=Players(switch=local.watch),
        channels=channel_aliases(settings.tools),
        levels=levels,
        resuming=resuming,
        written=running.writes_words,
        closeness=GrammarCloseness(running),
    )


def _on_channel(order: OnChannel, outcome: str | LimitReached | None) -> OrderDone | str:
    match outcome:
        case str():
            return outcome
        case LimitReached():
            return OrderDone(order=order.intent, channel=order.channel, at_limit=True)
        case None:
            return OrderDone(order=order.intent, channel=order.channel, at_limit=False)
        case _:
            assert_never(outcome)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunningOrders:
    direct: DirectOrders

    async def run(self, words: str, /) -> OrderDone | str:
        recognition = self.direct.recognize(words)
        match recognition:
            case Order() as order:
                return await self._outcome(order)
            case Unrunnable(reason=reason):
                return reason
            case Unnamed() as unnamed:
                failure = await self.direct.run_unnamed(unnamed)
                return failure or OrderDone(order=unnamed.intent, channel=None, at_limit=False)
            case OnChannel() as on_channel:
                return _on_channel(on_channel, await self.direct.run_on_channel(on_channel))
            case Resume():
                self.direct.resume()
                return OrderDone(order=RESUME, channel=None, at_limit=False)
            case NotAnOrder():
                return "the words are no longer an order the bridge recognises"
            case _:
                assert_never(recognition)

    async def _outcome(self, order: Order) -> OrderDone | str:
        outcome = await self.direct.run_named(order)
        match outcome:
            case Done():
                return OrderDone(order=order.intent, channel=None, at_limit=False)
            case Failed(reason=reason):
                return reason
            case _:
                assert_never(outcome)
