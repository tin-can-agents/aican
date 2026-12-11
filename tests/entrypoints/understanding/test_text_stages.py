import pytest

from aican.entrypoints.understanding.text_stages import Reply, ordering_of
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    OnChannel,
    Order,
    Resume,
    Unnamed,
    Unrunnable,
)
from aican.features.control.domain.calls import Call
from aican.features.conversation.domain.turn_taking import Ordering
from aican.features.understanding.domain.text_stages import through
from tests.entrypoints.conftest import Wire

CALL = Call(action={}, parameters={}, arguments={}, instance=None)


@pytest.mark.parametrize(
    ("reply", "ordering"),
    [
        (Order(alias="player", command="pause", intent=None, call=CALL, undo=None), Ordering.NAMED),
        (Unrunnable(alias="player", intent="pause", reason="none"), Ordering.NAMED),
        (OnChannel(intent="pause", channel="programs", slots=()), Ordering.NAMED),
        (Unnamed(intent="pause", slots=()), Ordering.UNNAMED),
        (Resume(), Ordering.RESUME),
    ],
)
def test_an_order_tells_whether_it_names_what_it_is_for(reply: Reply, ordering: Ordering) -> None:
    assert ordering_of(reply) is ordering


@pytest.mark.anyio
@pytest.mark.parametrize(("words", "left"), [("You.", None), ("Where are we?", "Where are we?")])
async def test_the_hallucinations_of_the_language_are_the_only_words_dropped(
    wire: Wire, words: str, left: str | None
) -> None:
    async with wire() as wired:
        assert through(wired.pipeline.before_the_agent.stages, words) == left
