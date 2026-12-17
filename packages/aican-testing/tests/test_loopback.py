from array import array
from contextlib import aclosing
from typing import Final

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category, Problem
from aican_testing.loopback import LOOPBACK, LoopbackTransportAdapter
from aican_testing.transport_conformance import Recorded, TransportConformance, context
from aican_transport.capabilities import Capabilities
from aican_transport.discovery import transport_adapter
from aican_transport.received import Frame, Overrun, Received, SpeakerJoined, SpeakerLeft, Written

pytestmark = pytest.mark.anyio

PATIENCE: Final = 5.0
FAST: Final[Section] = {"block": 10, "real_time": False, "queue": 1000}


class TestTheLoopbackConforms(TransportConformance):
    @pytest.fixture
    def transport_adapter(self) -> LoopbackTransportAdapter:
        return LoopbackTransportAdapter()

    @pytest.fixture
    def transport_section(self) -> Section:
        return FAST


def first_samples(frames: list[Frame]) -> list[int]:
    return [array("h", frame.pcm)[0] for frame in frames]


def frames_only(received: list[Received]) -> list[Frame]:
    return [item for item in received if isinstance(item, Frame)]


async def heard(section: Section, count: int) -> tuple[list[Frame], Recorded]:
    outgoing = Recorded()
    received: list[Received] = []
    async with LoopbackTransportAdapter().opened(section, context()) as transport:
        with anyio.fail_after(PATIENCE):
            async with aclosing(transport.carry(outgoing)) as items:
                received.extend([await anext(items) for _ in range(count)])
    return frames_only(received), outgoing


async def heard_after_a_discard(section: Section, count: int) -> list[Frame]:
    async with LoopbackTransportAdapter().opened(section, context()) as transport:
        with anyio.fail_after(PATIENCE):
            async with aclosing(transport.carry(Recorded())) as items:
                first = await anext(items)
                transport.discard()
                rest = [await anext(items) for _ in range(count - 1)]
    return frames_only([first, *rest])


FRAMES_TO_OVERFLOW = 3


async def let_the_device_turn(times: int) -> None:
    for _ in range(times):
        await anyio.lowlevel.checkpoint()


async def received_after_a_pause(section: Section) -> Received:
    async with LoopbackTransportAdapter().opened(section, context()) as transport:
        with anyio.fail_after(PATIENCE):
            async with aclosing(transport.carry(Recorded())) as items:
                _ = await anext(items)
                await let_the_device_turn(FRAMES_TO_OVERFLOW)
                return await anext(items)


async def capabilities() -> Capabilities:
    async with LoopbackTransportAdapter().opened({}, context()) as transport:
        return transport.capabilities


async def test_the_sound_pulled_comes_back_as_input() -> None:
    frames, _ = await heard(FAST, 3)
    assert first_samples(frames) == [257, 514, 771]


async def test_the_sound_pulled_comes_back_after_the_delay() -> None:
    frames, _ = await heard({**FAST, "delay": 0.02}, 4)
    assert first_samples(frames) == [0, 0, 257, 514]


async def test_a_sound_pulled_comes_back_at_the_time_it_was_due() -> None:
    frames, outgoing = await heard({**FAST, "delay": 0.02}, 3)
    assert outgoing.asked[0][1] == frames[2].at


async def test_the_sound_comes_back_with_the_gain() -> None:
    frames, _ = await heard({**FAST, "gain": 0.5}, 2)
    assert first_samples(frames) == [128, 257]


async def test_the_gain_saturates_instead_of_wrapping() -> None:
    frames, _ = await heard({**FAST, "gain": 1000.0}, 1)
    assert first_samples(frames) == [32767]


async def test_the_positions_count_the_samples_of_each_frame() -> None:
    frames, _ = await heard({**FAST, "block": 20}, 3)
    assert [frame.position for frame in frames] == [0, 960, 1920]


async def test_a_discard_drops_what_was_pulled_and_not_yet_played() -> None:
    frames = await heard_after_a_discard({"block": 10, "delay": 0.02}, 4)
    assert first_samples(frames) == [0, 0, 0, 514]


async def test_a_full_queue_drops_the_oldest_frame_and_counts_it() -> None:
    assert isinstance(await received_after_a_pause({"block": 10, "real_time": False, "queue": 1}), Overrun)


async def test_the_loopback_declares_exact_timing_and_echoes_what_it_plays_and_writes() -> None:
    assert await capabilities() == Capabilities(
        cancels_echo=False,
        exact_timing=True,
        several_speakers=False,
        overlaps=True,
        tells_presence=False,
        carries_text=True,
    )


async def read_back(text: str) -> Received:
    async with LoopbackTransportAdapter().opened(FAST, context()) as transport:
        with anyio.fail_after(PATIENCE):
            async with aclosing(transport.carry(Recorded())) as items:
                _ = await anext(items)
                _ = await transport.write(text)
                return await anext(items)


async def written_without_a_carry() -> bool:
    async with LoopbackTransportAdapter().opened(FAST, context()) as transport:
        return await transport.write("Hello")


async def test_a_message_written_on_the_loopback_comes_back_from_its_speaker() -> None:
    assert await read_back("Hello") == Written(speaker=LOOPBACK, text="Hello")


async def test_a_message_written_while_nothing_is_carried_is_said_not_written() -> None:
    assert not await written_without_a_carry()


async def presences(section: Section, count: int) -> list[Received]:
    told: list[Received] = []
    async with LoopbackTransportAdapter().opened(section, context()) as transport:
        with anyio.fail_after(PATIENCE):
            async with aclosing(transport.carry(Recorded())) as items:
                while len(told) < count:
                    told.extend([each for each in (await anext(items),) if not isinstance(each, Frame)])
    return told


async def test_the_speaker_of_the_loopback_arrives_then_leaves_when_told_to() -> None:
    assert await presences({"block": 10, "visits": [0.0, 0.01]}, 2) == [
        SpeakerJoined(speaker=LOOPBACK),
        SpeakerLeft(speaker=LOOPBACK),
    ]


async def test_a_loopback_whose_speaker_comes_tells_its_presence() -> None:
    async with LoopbackTransportAdapter().opened({**FAST, "visits": [1.0]}, context()) as transport:
        assert transport.capabilities.tells_presence


def test_the_loopback_runs_everywhere() -> None:
    assert LoopbackTransportAdapter().available()


def test_a_setting_out_of_its_range_is_a_problem() -> None:
    assert LoopbackTransportAdapter().problems({"delay": -1.0}) == [
        Problem(
            category=Category.COULD_NOT_START,
            message="delay: Input should be greater than or equal to 0",
            detail="greater_than_equal",
        )
    ]


def test_an_unknown_setting_is_a_problem() -> None:
    assert LoopbackTransportAdapter().problems({"colour": "blue"}) == [
        Problem(
            category=Category.COULD_NOT_START,
            message="colour: Extra inputs are not permitted",
            detail="extra_forbidden",
        )
    ]


def test_a_setting_of_the_wrong_type_is_a_problem() -> None:
    assert LoopbackTransportAdapter().problems({"real_time": "yes"}) == [
        Problem(
            category=Category.COULD_NOT_START, message="real_time: Input should be a valid boolean", detail="bool_type"
        )
    ]


def test_the_core_finds_the_loopback_by_the_name_written_in_the_settings() -> None:
    assert isinstance(transport_adapter("loopback"), LoopbackTransportAdapter)
