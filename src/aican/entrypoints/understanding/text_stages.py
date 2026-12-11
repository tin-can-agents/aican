from typing import TYPE_CHECKING, assert_never

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    OnChannel,
    Order,
    Resume,
    Unnamed,
    Unrunnable,
)
from aican.features.conversation.domain.turn_taking import Ordering
from aican.features.hearing.abilities.transcribe.implementation.text_filters import HallucinationFilter
from aican.features.hearing.domain.noise import Hallucinations

if TYPE_CHECKING:
    from aican.configuration.language import LanguagePack
    from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
    from aican.features.understanding.domain.text_stages import TextStage


type Reply = Order | Unrunnable | Unnamed | OnChannel | Resume


def text_stages(language: LanguagePack, orders: DirectOrders) -> tuple[TextStage[Reply], ...]:
    hallucinations = Hallucinations(texts=language.hallucinations, prefixes=language.hallucination_prefixes)
    return (HallucinationFilter(hallucinations), orders)


def ordering_of(reply: Reply) -> Ordering:
    match reply:
        case Order() | Unrunnable() | OnChannel():
            return Ordering.NAMED
        case Unnamed():
            return Ordering.UNNAMED
        case Resume():
            return Ordering.RESUME
        case _:
            assert_never(reply)
