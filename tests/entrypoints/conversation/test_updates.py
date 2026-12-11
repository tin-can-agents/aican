import pytest

from aican.entrypoints.conversation.updates import relay_updates
from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    ClipStopRequested,
    SessionUpdate,
    TurnEnded,
)
from aican.features.conversation.domain.turn_taking import (
    Asked,
    AssistantIdle,
    ClipStopAsked,
    Event,
    Recording,
    TurnOver,
)
from tests.entrypoints.conftest import Wire, taken

pytestmark = pytest.mark.anyio

CLIP = Recording(name="Clip", path="/clip.mp3")


async def relayed(wire: Wire, update: SessionUpdate) -> list[Event]:
    async with wire() as wired:
        await wired.updates.send(update)
        wired.updates.close()
        await relay_updates(wired.side, wired.tunable.events)
        return taken(wired.events)


@pytest.mark.parametrize(
    ("update", "events"),
    [
        (
            AgentMessageChunk(text="Hello to you. Here is the answer.", recording=None, closing=False),
            [Asked(sentences=("Hello to you.", "Here is the answer."), ending=False)],
        ),
        (
            AgentMessageChunk(text="Listen.", recording=CLIP, closing=True),
            [Asked(sentences=("Listen.", CLIP), ending=True)],
        ),
        (TurnEnded(working=False), [AssistantIdle(), TurnOver()]),
    ],
)
async def test_what_the_agent_says_and_does_reaches_the_conversation(
    wire: Wire, update: SessionUpdate, events: list[Event]
) -> None:
    assert await relayed(wire, update) == events


async def test_the_agent_may_stop_the_clip_that_plays(wire: Wire) -> None:
    (event,) = await relayed(wire, ClipStopRequested())
    assert isinstance(event, ClipStopAsked)
