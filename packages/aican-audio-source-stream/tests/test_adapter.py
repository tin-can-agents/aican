import pytest
from aican_audio_source.audio import Audio
from aican_audio_source_stream.adapter import StreamAudioSourceAdapter
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance, context

pytestmark = pytest.mark.anyio

UNREACHABLE: Section = {"url": "http://127.0.0.1:9/radio.mp3", "timeout": 1}


class TestStreamAudioSourceConforms(AudioSourceConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> StreamAudioSourceAdapter:
        return StreamAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self) -> Section:
        return UNREACHABLE


async def test_it_picks_a_live_stream() -> None:
    async with StreamAudioSourceAdapter().opened(UNREACHABLE, context()) as source:
        assert source is not None
        picked = source.pick()
        assert isinstance(picked, Audio)
        assert picked.live


def test_it_says_the_host_and_the_path_of_the_stream() -> None:
    assert StreamAudioSourceAdapter().location(UNREACHABLE) == "127.0.0.1/radio.mp3"


def test_an_address_that_is_not_http_is_a_problem() -> None:
    assert [problem.detail for problem in StreamAudioSourceAdapter().problems({"url": "ftp://radio"})] == ["url"]


def test_it_is_available_everywhere() -> None:
    assert StreamAudioSourceAdapter().available()
