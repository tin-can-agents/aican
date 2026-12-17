import itertools
import time
from collections.abc import Mapping
from contextlib import aclosing
from typing import TYPE_CHECKING, ClassVar, Final, cast

import anyio
import anyio.lowlevel
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_transport.audio import BLOCK_BYTES, WIDTH
from aican_transport.received import Frame, Received, Written
from aican_transport.settings import TABLE

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_transport.ports import Transport, TransportAdapter

PATIENCE: Final = 10.0
FRAMES: Final = 8
QUIET: Final = 0.1
MESSAGE: Final = "A message."


class Recorded:
    def __init__(self) -> None:
        self.asked: list[tuple[int, float]] = []

    def __call__(self, size: int, due: float, /) -> bytes:
        self.asked.append((size, due))
        return bytes([len(self.asked) % 256]) * size


def context() -> Context:
    return Context(brick="transport", clock=time.monotonic, publish=Bus(buffer=1).publish)


def nothing_wrong(wrongs: list[str]) -> None:
    if wrongs:
        raise AssertionError("\n".join(wrongs))


def _frame(item: Received) -> list[Frame]:
    return [item] if isinstance(item, Frame) else []


async def _frames(transport: Transport, outgoing: Recorded, count: int) -> list[Frame]:
    frames: list[Frame] = []
    with anyio.fail_after(PATIENCE):
        async with aclosing(transport.carry(outgoing)) as received:
            while len(frames) < count:
                frames.extend(_frame(await anext(received)))
    return frames


async def carried(adapter: TransportAdapter, section: Section, count: int) -> tuple[list[Frame], Recorded]:
    outgoing = Recorded()
    async with adapter.opened(section, context()) as transport:
        frames = await _frames(transport, outgoing, count)
    return frames, outgoing


async def carried_after_a_discard(adapter: TransportAdapter, section: Section, count: int) -> list[Frame]:
    async with adapter.opened(section, context()) as transport:
        first = await _frames(transport, Recorded(), 1)
        transport.discard()
        return first + await _frames(transport, Recorded(), count)


def _late(outgoing: Recorded, closed: int) -> list[str]:
    return [f"a closed carry pulled {size} bytes due at {due}" for size, due in outgoing.asked[closed:]]


async def pulled_after_its_carry(adapter: TransportAdapter, section: Section) -> list[str]:
    outgoing = Recorded()
    async with adapter.opened(section, context()) as transport:
        _ = await _frames(transport, outgoing, FRAMES)
        closed = len(outgoing.asked)
        await anyio.sleep(QUIET)
    return _late(outgoing, closed)


async def pulled_while_another_carries(adapter: TransportAdapter, section: Section) -> list[str]:
    old = Recorded()
    async with adapter.opened(section, context()) as first, adapter.opened(section, context()) as second:
        _ = await _frames(first, old, FRAMES)
        closed = len(old.asked)
        _ = await _frames(second, Recorded(), FRAMES)
    return _late(old, closed)


def _running() -> frozenset[int]:
    return frozenset(task.id for task in anyio.get_running_tasks())


async def _cancelled_while_carrying(transport: Transport) -> None:
    async with aclosing(transport.carry(Recorded())) as received:
        _ = await anext(received)
        with anyio.CancelScope() as scope:
            scope.cancel()
            _ = await anext(received)


async def left_behind_after_a_cancelled_carry(adapter: TransportAdapter, section: Section) -> list[str]:
    before = _running()
    with anyio.fail_after(PATIENCE):
        async with adapter.opened(section, context()) as transport:
            await _cancelled_while_carrying(transport)
    left = _running() - before
    return [f"leaving after a cancelled carry left {len(left)} tasks behind"] * bool(left)


async def pulled_while_opening(adapter: TransportAdapter, section: Section) -> list[str]:
    outgoing = Recorded()
    async with adapter.opened(section, context()):
        await anyio.lowlevel.checkpoint()
    return [f"opening pulled {size} bytes due at {due}" for size, due in outgoing.asked]


async def unsaid(adapter: TransportAdapter, section: Section) -> list[str]:
    async with adapter.opened(section, context()) as transport:
        written = await transport.write("A message.")
    return [] if written in {True, False} else [f"writing a message said {written!r}"]


async def _gathered(
    received: AsyncGenerator[Received], items: list[Received], enough: Callable[[list[Received]], bool]
) -> None:
    while not enough(items):
        items.append(await anext(received))


def _framed(items: list[Received]) -> bool:
    return any(isinstance(item, Frame) for item in items)


def _messaged(items: list[Received]) -> bool:
    return any(isinstance(item, Written) for item in items)


def _counted(count: int) -> Callable[[list[Received]], bool]:
    return lambda items: sum(isinstance(item, Frame) for item in items) >= count


def messages(items: list[Received]) -> list[Written]:
    return [item for item in items if isinstance(item, Written)]


async def _read_back(transport: Transport, received: AsyncGenerator[Received], items: list[Received]) -> bool:
    with anyio.fail_after(PATIENCE):
        await _gathered(received, items, _framed)
    written = await transport.write(MESSAGE)
    if transport.capabilities.carries_text:
        with anyio.move_on_after(PATIENCE):
            await _gathered(received, items, _messaged)
    return written


async def written_while_carrying(adapter: TransportAdapter, section: Section) -> tuple[bool, bool, list[Written]]:
    items: list[Received] = []
    async with adapter.opened(section, context()) as transport:
        async with aclosing(transport.carry(Recorded())) as received:
            written = await _read_back(transport, received, items)
        return transport.capabilities.carries_text, written, messages(items)


async def received_while_carrying(
    adapter: TransportAdapter, section: Section, count: int
) -> tuple[bool, list[Received]]:
    items: list[Received] = []
    async with adapter.opened(section, context()) as transport:
        with anyio.fail_after(PATIENCE):
            async with aclosing(transport.carry(Recorded())) as received:
                await _gathered(received, items, _counted(count))
        return transport.capabilities.carries_text, items


def unwritten(*, carries: bool, written: bool) -> list[str]:
    return ["a transport that carries text could not write a message"] * (carries and not written)


def unread(delivered: list[Written], expected: str, *, carries: bool) -> list[str]:
    came = any(each.text == expected for each in delivered)
    return [f"the message {expected!r} written in the room never came"] * (carries and not came)


def stray(items: list[Received], *, carries: bool) -> list[str]:
    return [
        f"a transport that does not carry text delivered {each.text!r}, written by {each.speaker.id}"
        for each in messages(items)
        if not carries
    ]


def anonymous_messages(delivered: list[Written]) -> list[str]:
    return [f"the message {each.text!r} names no speaker" for each in delivered if not each.speaker.id]


def undescribed(adapter: TransportAdapter) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    return [f"the setting {name} has no description" for name, field in named.items() if not _described(field)]


def unshared(adapter: TransportAdapter) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    shared = cast("Mapping[str, object]", TABLE["properties"])
    return [f"the table holds no {name}, which every transport shares" for name in shared if name not in named]


def _described(field: object) -> bool:
    return isinstance(field, Mapping) and bool(cast("Mapping[str, object]", field).get("description"))


def problems(adapter: TransportAdapter, section: Section) -> list[str]:
    return [f"{problem.category.value}: {problem.message} ({problem.detail})" for problem in adapter.problems(section)]


def broken_blocks(sizes: list[int]) -> list[str]:
    return [f"{size} bytes is not a whole number of 10 ms" for size in sizes if size <= 0 or size % BLOCK_BYTES]


def uncounted(frames: list[Frame]) -> list[str]:
    return [
        f"position {later.position} follows {earlier.position} and its {len(earlier.pcm) // WIDTH} samples"
        for earlier, later in itertools.pairwise(frames)
        if later.position < earlier.position + len(earlier.pcm) // WIDTH
    ]


def backwards(frames: list[Frame]) -> list[str]:
    return [
        f"captured at {later.at} after a frame captured at {earlier.at}"
        for earlier, later in itertools.pairwise(frames)
        if later.at < earlier.at
    ]


def anonymous(frames: list[Frame]) -> list[str]:
    return [f"the frame at position {frame.position} names no speaker" for frame in frames if not frame.speaker.id]


def missing(frames: list[Frame], count: int) -> list[str]:
    return [] if len(frames) == count else [f"{len(frames)} frames received instead of {count}"]


class TransportConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    @pytest.fixture
    def transport_message(self) -> str:
        return MESSAGE

    def test_every_setting_of_the_adapter_has_a_description(self, transport_adapter: TransportAdapter) -> None:
        nothing_wrong(undescribed(transport_adapter))

    def test_the_table_holds_the_keys_every_transport_shares(self, transport_adapter: TransportAdapter) -> None:
        nothing_wrong(unshared(transport_adapter))

    def test_the_settings_given_raise_no_problem(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        nothing_wrong(problems(transport_adapter, transport_section))

    async def test_opening_pulls_no_audio(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        nothing_wrong(await pulled_while_opening(transport_adapter, transport_section))

    async def test_a_closed_carry_pulls_nothing_more(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        nothing_wrong(await pulled_after_its_carry(transport_adapter, transport_section))

    async def test_only_the_transport_that_carries_pulls_while_another_stays_open(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        nothing_wrong(await pulled_while_another_carries(transport_adapter, transport_section))

    async def test_leaving_after_a_carry_cancelled_midway_ends_and_leaves_no_task_behind(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        nothing_wrong(await left_behind_after_a_cancelled_carry(transport_adapter, transport_section))

    async def test_each_frame_received_lasts_a_whole_number_of_ten_milliseconds(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        frames, _ = await carried(transport_adapter, transport_section, FRAMES)
        nothing_wrong(broken_blocks([len(frame.pcm) for frame in frames]))

    async def test_each_size_pulled_is_a_whole_number_of_ten_milliseconds(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        _, outgoing = await carried(transport_adapter, transport_section, FRAMES)
        nothing_wrong(broken_blocks([size for size, _ in outgoing.asked]))

    async def test_the_positions_count_samples(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        frames, _ = await carried(transport_adapter, transport_section, FRAMES)
        nothing_wrong(uncounted(frames))

    async def test_the_capture_times_follow_one_another(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        frames, _ = await carried(transport_adapter, transport_section, FRAMES)
        nothing_wrong(backwards(frames))

    async def test_every_frame_names_its_speaker(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        frames, _ = await carried(transport_adapter, transport_section, FRAMES)
        nothing_wrong(anonymous(frames))

    async def test_a_message_is_written_or_said_not_to_be(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        nothing_wrong(await unsaid(transport_adapter, transport_section))

    async def test_a_transport_that_carries_text_writes_a_message(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        carries, written, _ = await written_while_carrying(transport_adapter, transport_section)
        nothing_wrong(unwritten(carries=carries, written=written))

    async def test_a_transport_that_carries_text_delivers_a_message_written_in_its_room(
        self, transport_adapter: TransportAdapter, transport_section: Section, transport_message: str
    ) -> None:
        carries, _, delivered = await written_while_carrying(transport_adapter, transport_section)
        nothing_wrong(unread(delivered, transport_message, carries=carries))

    async def test_every_message_delivered_names_its_speaker(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        _, _, delivered = await written_while_carrying(transport_adapter, transport_section)
        nothing_wrong(anonymous_messages(delivered))

    async def test_a_transport_that_does_not_carry_text_delivers_no_message(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        carries, items = await received_while_carrying(transport_adapter, transport_section, FRAMES)
        nothing_wrong(stray(items, carries=carries))

    async def test_the_sound_still_comes_after_a_discard(
        self, transport_adapter: TransportAdapter, transport_section: Section
    ) -> None:
        frames = await carried_after_a_discard(transport_adapter, transport_section, FRAMES)
        nothing_wrong(missing(frames, FRAMES + 1))
