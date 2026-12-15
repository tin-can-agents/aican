import anyio
import anyio.lowlevel
import pytest

from aican.configuration.language import language_pack
from aican.entrypoints.conversation.call import call_ended, call_failed, call_left, call_started, voice_followed
from aican.entrypoints.lifecycle import Watch
from aican.features.conversation.domain.turn_taking import (
    AgentFailed,
    Asked,
    ConversationEnded,
    Event,
    LeaveAsked,
    VoiceFailed,
    VoiceLoading,
    VoiceReady,
)
from aican.features.speaking.domain.text import sentences_of
from tests.entrypoints.conftest import Wire, Wired, taken

pytestmark = pytest.mark.anyio

ENGLISH = language_pack("en")
READY = VoiceReady(sentences=sentences_of(ENGLISH.voice_ready))


async def started(wired: Wired, *, ready: bool = True, given_up: bool = False) -> list[Event]:
    wired.tunable.kit.sides.voice_watch.record(ready=ready, given_up=given_up)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(call_started, wired.tunable)
        await anyio.wait_all_tasks_blocked()
        wired.tunable.kit.sides.voice_watch.record(ready=True)
    await anyio.wait_all_tasks_blocked()
    return taken(wired.events)


async def test_a_call_starts_with_the_greeting_once_the_voice_is_ready(wire: Wire) -> None:
    async with wire() as wired:
        events = await started(wired)
        (greeting,) = wired.acknowledging.already
    assert events == [READY, Asked(sentences=sentences_of(greeting), ending=False)]


async def test_a_call_that_starts_before_the_voice_is_told_that_it_loads(wire: Wire) -> None:
    async with wire() as wired:
        events = await started(wired, ready=False)
    assert events[:2] == [VoiceLoading(said=False), READY]


async def test_a_call_that_woke_the_bridge_with_a_notice_does_not_say_it_twice(wire: Wire) -> None:
    async with wire() as wired:
        wired.tunable.running.said_to_start = True
        events = await started(wired)
    assert events[:2] == [VoiceLoading(said=True), READY]


async def test_the_person_may_ask_to_end_the_session(wire: Wire) -> None:
    async with wire() as wired:
        await call_left(wired.tunable)
        (asked,) = taken(wired.events)
    assert isinstance(asked, LeaveAsked)


async def test_a_call_whose_voice_could_not_start_is_told_so_then_goes_on_once_it_does(wire: Wire) -> None:
    async with wire() as wired:
        events = await started(wired, ready=False, given_up=True)
    assert events[:2] == [VoiceFailed(), READY]


async def test_the_greeting_tells_of_the_tools_that_wait_to_be_accepted(wire: Wire) -> None:
    async with wire(tools=[{"alias": "radio", "command": "radio"}]) as wired:
        (_, asked) = await started(wired)
    assert isinstance(asked, Asked)
    assert asked.sentences[-1] == ENGLISH.waiting_tool.format(tool="radio")


async def test_the_clips_are_voiced_at_the_first_call_alone(wire: Wire) -> None:
    async with wire() as wired:
        voices = wired.pipeline.after_the_agent.voices
        before = voices.ready
        _ = await started(wired)
        _ = await started(wired)
        assert (before, voices.ready) == (False, True)


async def test_a_call_that_ends_takes_nothing_heard_any_more(wire: Wire) -> None:
    async with wire() as wired:
        _ = await started(wired)
        await call_ended(wired.tunable)
        assert (wired.tunable.running.voice_ready, taken(wired.events)) == (False, [ConversationEnded()])


async def test_an_agent_that_could_not_start_is_told_to_the_conversation(wire: Wire) -> None:
    async with wire() as wired:
        await call_failed(wired.tunable)
        assert taken(wired.events) == [AgentFailed()]


async def told_after(*verdicts: bool) -> list[str]:
    watch, told = Watch(), list[str]()

    async def tell(text: str) -> None:
        await anyio.lowlevel.checkpoint()
        told.append(text)

    watch.record(ready=True)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(voice_followed, watch, tell, "Back.")
        await anyio.wait_all_tasks_blocked()
        for verdict in verdicts:
            watch.record(ready=verdict)
            await anyio.wait_all_tasks_blocked()
        tasks.cancel_scope.cancel()
    return told


@pytest.mark.parametrize(
    ("verdicts", "told"),
    [((), 0), ((True,), 0), ((False,), 0), ((False, True), 1), ((False, False, True), 1), ((False, True) * 2, 2)],
)
async def test_the_agent_is_told_each_time_the_voice_comes_back(verdicts: tuple[bool, ...], told: int) -> None:
    assert await told_after(*verdicts) == ["Back."] * told
