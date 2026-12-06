from contextlib import aclosing

import pytest
from aican_kernel.adapter import Section
from aican_testing.tool_sound_conformance import ToolSoundConformance, context
from aican_tool_sound_none.adapter import NoToolSoundAdapter, Sounds

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestNoToolSoundConforms(ToolSoundConformance):
    @pytest.fixture
    def tool_sound_adapter(self) -> NoToolSoundAdapter:
        return NoToolSoundAdapter()

    @pytest.fixture
    def tool_sound_section(self) -> Section:
        return NOTHING


async def test_it_brings_in_no_sound() -> None:
    async with NoToolSoundAdapter().opened(NOTHING, context()) as sound, aclosing(sound.heard()) as heard:
        assert [chunk async for chunk in heard] == []


def test_it_points_no_program_at_an_output() -> None:
    assert NoToolSoundAdapter().output(NOTHING) is None


def test_it_is_available_everywhere() -> None:
    assert NoToolSoundAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    problems = NoToolSoundAdapter().problems({"sink": "aican"})
    assert [problem.detail for problem in problems] == ["sink"]


async def test_the_sounds_it_is_given_are_heard_in_order() -> None:
    assert [chunk async for chunk in Sounds(chunks=(b"\x01\x00", b"\x02\x00")).heard()] == [b"\x01\x00", b"\x02\x00"]
