from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from typing import Final

import pytest
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.problems import Problem
from aican_testing.loopback import LoopbackTransportAdapter
from aican_testing.transport_conformance import (
    backwards,
    broken_blocks,
    missing,
    nothing_wrong,
    pulled_while_another_carries,
    uncounted,
)
from aican_transport.capabilities import Capabilities
from aican_transport.ports import Outgoing, Transport
from aican_transport.received import Frame, Received, Speaker

SOMEONE = Speaker(id="someone", name="Someone")
FAST: Final[Section] = {"block": 10, "real_time": False, "queue": 1000}


class SecondSessionRefusedError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Alone:
    transport: Transport

    @property
    def capabilities(self) -> Capabilities:
        return replace(self.transport.capabilities, overlaps=False)

    def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        return self.transport.carry(outgoing)

    def discard(self) -> None:
        self.transport.discard()

    async def write(self, text: str, /) -> bool:
        return await self.transport.write(text)


@dataclass(slots=True)
class OneSessionAtATime:
    loopback: LoopbackTransportAdapter = field(default_factory=LoopbackTransportAdapter)
    sessions: int = 0

    @property
    def schema(self) -> Schema:
        return self.loopback.schema

    def available(self) -> bool:
        return True

    def problems(self, section: Section, /) -> list[Problem]:
        return self.loopback.problems(section)

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Transport]:
        if self.sessions:
            raise SecondSessionRefusedError
        self.sessions += 1
        async with self.loopback.opened(section, context) as transport:
            yield Alone(transport)


def frame(*, position: int, at: float) -> Frame:
    return Frame(pcm=bytes(960), at=at, position=position, speaker=SOMEONE)


def test_a_check_with_nothing_wrong_passes() -> None:
    nothing_wrong([])


def test_a_check_that_finds_something_wrong_fails_and_says_what() -> None:
    with pytest.raises(AssertionError, match="first\nsecond"):
        nothing_wrong(["first", "second"])


def test_a_size_that_is_not_a_whole_number_of_ten_milliseconds_is_wrong() -> None:
    assert broken_blocks([960, 100, 0]) == [
        "100 bytes is not a whole number of 10 ms",
        "0 bytes is not a whole number of 10 ms",
    ]


def test_a_position_that_does_not_count_the_samples_before_it_is_wrong() -> None:
    assert uncounted([frame(position=0, at=0.0), frame(position=100, at=0.01)]) == [
        "position 100 follows 0 and its 480 samples"
    ]


def test_a_frame_captured_before_the_one_it_follows_is_wrong() -> None:
    assert backwards([frame(position=0, at=1.0), frame(position=480, at=0.5)]) == [
        "captured at 0.5 after a frame captured at 1.0"
    ]


def test_too_few_frames_is_wrong() -> None:
    assert missing([], 2) == ["0 frames received instead of 2"]


@pytest.mark.anyio
async def test_a_transport_that_does_not_overlap_is_never_opened_twice_side_by_side() -> None:
    assert await pulled_while_another_carries(OneSessionAtATime(), FAST) == []
