import pytest
from aican_audio_source_none.adapter import NoAudioSourceAdapter
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

pytestmark = pytest.mark.anyio

NOTHING: Section = {}


class TestNoAudioSourceConforms(AudioSourceConformance, AdapterConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> NoAudioSourceAdapter:
        return NoAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self) -> Section:
        return NOTHING

    @pytest.fixture
    def adapter(self, audio_source_adapter: NoAudioSourceAdapter) -> NoAudioSourceAdapter:
        return audio_source_adapter

    @pytest.fixture
    def section(self, audio_source_section: Section) -> Section:
        return audio_source_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_gives_no_audio() -> None:
    async with NoAudioSourceAdapter().opened(NOTHING, context("audio_source", NOTHING)) as source:
        assert source is None


def test_it_is_available_everywhere() -> None:
    assert NoAudioSourceAdapter().available()


def test_a_setting_given_to_it_is_a_problem() -> None:
    assert [problem.detail for problem in NoAudioSourceAdapter().problems({"path": "x"})] == ["path"]


def test_it_says_where_it_plays_from() -> None:
    assert NoAudioSourceAdapter().location(NOTHING) == "no audio"
