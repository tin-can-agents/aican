import pytest
from aican_tool_sound.entries import Entry
from aican_tool_sound_none.implementation.memory.sounds import Sounds


@pytest.mark.anyio
async def test_the_sounds_it_is_given_are_heard_in_order() -> None:
    sounds = Sounds(chunks=(b"\x01\x00", b"\x02\x00"))
    assert [chunk async for chunk in sounds.heard(Entry.ALARM)] == [b"\x01\x00", b"\x02\x00"]
