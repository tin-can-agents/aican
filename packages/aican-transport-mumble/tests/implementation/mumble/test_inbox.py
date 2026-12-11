import anyio
import pytest
from aican_transport.received import Frame, Overrun, Received, Speaker, SpeakerJoined
from aican_transport_mumble.implementation.mumble.inbox import Inbox

pytestmark = pytest.mark.anyio

SOMEONE = Speaker(id="someone", name="Someone")
TEN_MS = bytes(960)


def frame(position: int) -> Frame:
    return Frame(pcm=TEN_MS, at=0.0, position=position, speaker=SOMEONE)


async def taken(inbox: Inbox, count: int) -> list[Received]:
    return [await inbox.next() for _ in range(count)]


async def test_what_is_put_comes_out_in_order() -> None:
    inbox = Inbox(3)
    inbox.put(frame(0))
    inbox.put(SpeakerJoined(speaker=SOMEONE))
    assert await taken(inbox, 2) == [frame(0), SpeakerJoined(speaker=SOMEONE)]


async def test_the_oldest_frame_is_dropped_when_the_bound_is_reached_and_an_overrun_counts_its_samples() -> None:
    inbox = Inbox(2)
    for position in (0, 480, 960):
        inbox.put(frame(position))
    assert await taken(inbox, 3) == [Overrun(dropped=480), frame(480), frame(960)]


async def test_an_overrun_is_told_once() -> None:
    inbox = Inbox(2)
    for position in (0, 480, 960):
        inbox.put(frame(position))
    _ = await taken(inbox, 2)
    inbox.put(frame(1440))
    assert await taken(inbox, 2) == [frame(960), frame(1440)]


async def test_a_fact_that_is_not_a_frame_is_never_dropped() -> None:
    inbox = Inbox(1)
    inbox.put(SpeakerJoined(speaker=SOMEONE))
    inbox.put(frame(0))
    inbox.put(frame(480))
    assert await taken(inbox, 3) == [Overrun(dropped=480), SpeakerJoined(speaker=SOMEONE), frame(480)]


async def test_a_reader_waits_for_what_comes() -> None:
    inbox = Inbox(1)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(_put_later, inbox)
        with anyio.fail_after(5):
            assert await inbox.next() == frame(0)


async def _put_later(inbox: Inbox) -> None:
    await anyio.sleep(0.01)
    inbox.put(frame(0))
