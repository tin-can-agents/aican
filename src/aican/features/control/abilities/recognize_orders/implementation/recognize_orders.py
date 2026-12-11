import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, assert_never

from aican.features.control.abilities.recognize_orders.domain.approximation import approximated, closest
from aican.features.control.abilities.recognize_orders.domain.channel_orders import (
    aimed_on_channel,
    remembered_on_channel,
)
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    LimitReached,
    NotAnOrder,
    OnChannel,
    Order,
    Recognition,
    Resume,
    Unnamed,
    Unrunnable,
    level_order,
    recognized,
)
from aican.features.control.abilities.recognize_orders.domain.hushes import HUSH, UNHUSH, on_channel
from aican.features.control.abilities.recognize_orders.domain.standards import aim_of
from aican.features.control.abilities.recognize_orders.domain.undoing import Inverse, Restoring, restored
from aican.features.control.abilities.recognize_orders.domain.unnamed_orders import (
    Aimed,
    Unaimed,
    aimed,
    aimed_as,
    remembered,
    remembered_named,
)
from aican.features.control.domain.ports import Done, Failed

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aican.features.control.abilities.recognize_orders.domain.ports import (
        Closeness,
        Grammar,
        Levels,
        Players,
        Resuming,
    )
    from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire
    from aican.features.control.domain.calls import Call
    from aican.features.control.domain.ports import Calls, Outcome

logger = logging.getLogger(__name__)


def _log(text: str, recognition: Recognition) -> None:
    match recognition:
        case Order(alias=alias, command=command):
            logger.info("direct order: %r is %s of %s", text, command, alias)
        case Unrunnable(alias=alias, intent=intent, reason=reason):
            logger.info("direct order: %r asks %s of %s, which cannot run: %s", text, intent, alias, reason)
        case Unnamed(intent=intent):
            logger.info("direct order: %r is %s without the name of a tool", text, intent)
        case OnChannel(intent=intent, channel=channel):
            logger.info("direct order: %r is %s aimed at the %s channel", text, intent, channel)
        case Resume():
            logger.info("direct order: %r asks to resume the conversation", text)
        case NotAnOrder():
            pass
        case _:
            assert_never(recognition)


@dataclass(slots=True, kw_only=True)
class DirectOrders:
    grammar: Grammar
    repertoire: Repertoire
    calls: Calls
    players: Players
    channels: Mapping[str, frozenset[str]]
    levels: Levels
    resuming: Resuming
    written: Callable[[], bool]
    closeness: Closeness
    paused: frozenset[str] = frozenset()
    hushed: frozenset[str] = frozenset()

    def __call__(self, words: str, /) -> str | Order | Unrunnable | Unnamed | OnChannel | Resume:
        recognition = self.recognize(words)
        return words if isinstance(recognition, NotAnOrder) else recognition

    def recognize(self, text: str) -> Recognition:
        recognition = recognized(text, self.grammar(text), self.repertoire)
        if isinstance(recognition, NotAnOrder):
            recognition = self._approximated(text)
        if self.written():
            _log(text, recognition)
        return recognition

    def _approximated(self, text: str) -> Recognition:
        close = closest(text, self.grammar.sentences, self.closeness())
        if close is None:
            return NotAnOrder()
        recognition = approximated(self.grammar(close.sentence), close.sentence, self.repertoire)
        if self.written() and not isinstance(recognition, NotAnOrder):
            logger.info(
                "direct order: %r recognised by approximation as %r (score %.2f)", text, close.sentence, close.score
            )
        return recognition

    def resume(self) -> None:
        logger.info("resume order heard: the bridge calls the line again")
        self.resuming()

    async def run(self, order: Order) -> Outcome:
        return await self.calls.call(order.call)

    async def undoing(self, order: Order) -> Call | None:
        match order.undo:
            case None:
                return None
            case Inverse(call=call):
                return call
            case Restoring(reading=reading) as restoring:
                before = await self.calls.call(reading)
                return restored(restoring, before.value) if isinstance(before, Done) else None
            case _:
                assert_never(order.undo)

    async def run_named(self, order: Order) -> Outcome:
        running = self.players()
        outcome = await self.run(order)
        if isinstance(outcome, Done):
            self.paused = remembered_named(order, running, self.paused, self.repertoire.standards)
        return outcome

    async def _reached(self, aim: Aimed) -> tuple[frozenset[str], str | None]:
        outcomes = [(order, await self.run(order)) for order in aim.orders]
        done = frozenset(
            order.call.instance
            for order, outcome in outcomes
            if order.call.instance is not None and isinstance(outcome, Done)
        )
        failures = [
            *(f"{refusal.alias}: {refusal.reason}" for refusal in aim.refusals),
            *(f"{order.alias}: {outcome.reason}" for order, outcome in outcomes if isinstance(outcome, Failed)),
        ]
        return done, "; ".join(failures) or None

    async def _aimed(
        self, unnamed: Unnamed, aim: Aimed | Unaimed, paused: frozenset[str], told: str
    ) -> tuple[frozenset[str], str | None]:
        if isinstance(aim, Unaimed):
            logger.info("%s: %s reaches no tool: %s", told, unnamed.intent, aim.reason)
            return paused, aim.reason
        done, failure = await self._reached(aim)
        logger.info("%s: %s reached %s", told, unnamed.intent, ", ".join(sorted(done)) or "no tool")
        if failure is not None:
            logger.info("%s: %s failed: %s", told, unnamed.intent, failure)
        return remembered(unnamed, paused, done, self.repertoire.standards), failure

    async def run_unnamed(self, unnamed: Unnamed) -> str | None:
        aim = aimed(unnamed, self.players(), self.paused, self.repertoire)
        self.paused, failure = await self._aimed(unnamed, aim, self.paused, "direct order")
        return failure

    async def run_on_channel(self, order: OnChannel) -> str | LimitReached | None:
        level = level_order(order.intent)
        if level is not None:
            return self._leveled(order, louder=level.louder)
        aim = aimed_on_channel(order, self.players(), self.paused, self.repertoire, self.channels)
        if isinstance(aim, Unaimed):
            logger.info(
                "direct order: %s on the %s channel reaches no tool: %s", order.intent, order.channel, aim.reason
            )
            return aim.reason
        done, failure = await self._reached(aim)
        logger.info(
            "direct order: %s on the %s channel reached %s",
            order.intent,
            order.channel,
            ", ".join(sorted(done)) or "no tool",
        )
        self.paused = remembered_on_channel(order, self.paused, done, self.repertoire.standards)
        return failure

    def _leveled(self, order: OnChannel, *, louder: bool) -> LimitReached | None:
        if self.levels(order.channel, louder=louder):
            logger.info("direct order: %s moved the %s channel", order.intent, order.channel)
            return None
        logger.info("direct order: %s left the %s channel at its limit", order.intent, order.channel)
        return LimitReached(intent=order.intent, channel=order.channel)

    async def hush(self, aliases: frozenset[str], /, *, hushed: bool) -> None:
        unnamed = HUSH if hushed else UNHUSH
        running = on_channel(self.players(), aliases)
        whom = aim_of(self.repertoire.standards, unnamed.intent)
        aim = aimed_as(unnamed, whom, running, self.hushed, self.repertoire)
        self.hushed, _ = await self._aimed(unnamed, aim, self.hushed, "hushed channel")
