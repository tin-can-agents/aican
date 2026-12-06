import pytest
from aican_audio_source_none.adapter import NoAudioSourceAdapter
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance, context

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestNoAudioSourceConforms(AudioSourceConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> NoAudioSourceAdapter:
        return NoAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self) -> Section:
        return NOTHING


async def test_it_gives_no_audio() -> None:
    async with NoAudioSourceAdapter().opened(NOTHING, context()) as source:
        assert source is None


def test_it_is_available_everywhere() -> None:
    assert NoAudioSourceAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoAudioSourceAdapter().problems({"path": "x"})] == ["path"]


def test_it_says_where_it_plays_from() -> None:
    assert NoAudioSourceAdapter().location(NOTHING) == "no audio"
