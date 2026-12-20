from contextlib import aclosing

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_sound_conformance import ToolSoundConformance, context
from aican_tool_sound.entries import Entry
from aican_tool_sound_none.adapter import NoToolSoundAdapter

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestNoToolSoundConforms(ToolSoundConformance, AdapterConformance):
    @pytest.fixture
    def tool_sound_adapter(self) -> NoToolSoundAdapter:
        return NoToolSoundAdapter()

    @pytest.fixture
    def tool_sound_section(self) -> Section:
        return NOTHING

    @pytest.fixture
    def adapter(self, tool_sound_adapter: NoToolSoundAdapter) -> NoToolSoundAdapter:
        return tool_sound_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, tool_sound_section: Section) -> Section:
        return tool_sound_section


@pytest.mark.parametrize("entry", Entry)
async def test_it_brings_in_no_sound(entry: Entry) -> None:
    async with NoToolSoundAdapter().opened(NOTHING, context(NOTHING)) as sound, aclosing(sound.heard(entry)) as heard:
        assert [chunk async for chunk in heard] == []


@pytest.mark.parametrize("entry", Entry)
def test_it_points_no_program_at_an_output(entry: Entry) -> None:
    assert NoToolSoundAdapter().output(NOTHING, entry) is None


def test_it_is_available_everywhere() -> None:
    assert NoToolSoundAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    problems = NoToolSoundAdapter().problems({"sink": "aican"})
    assert [problem.detail for problem in problems] == ["sink"]
