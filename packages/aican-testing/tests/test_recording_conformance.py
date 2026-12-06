from dataclasses import dataclass, field

import pytest
from aican_recording.ports import Stream, Take
from aican_testing.recording_conformance import kept

pytestmark = pytest.mark.anyio


@dataclass
class Kept:
    streams: frozenset[Stream]
    takes: list[Take] = field(default_factory=list)

    async def keep(self, take: Take, /) -> None:
        self.takes.append(take)


async def test_a_take_is_kept_for_each_stream_asked_for() -> None:
    takes = Kept(frozenset({Stream.PLAYED}))
    await kept(takes)
    assert [take.stream for take in takes.takes] == [Stream.PLAYED]
