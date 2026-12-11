from pathlib import Path

import pytest
from aican_audio_source_file.adapter import FileAudioSourceAdapter
from aican_audio_source_file.domain.file import AudioFile
from aican_audio_source_file.settings import DEFAULT_TRACK
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing

pytestmark = pytest.mark.anyio


class TestFileAudioSourceConforms(AudioSourceConformance, AdapterConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> FileAudioSourceAdapter:
        return FileAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self, tmp_path: Path) -> Section:
        return {"path": str(tmp_path / "hold.wav")}

    @pytest.fixture
    def adapter(self, audio_source_adapter: FileAudioSourceAdapter) -> FileAudioSourceAdapter:
        return audio_source_adapter

    @pytest.fixture
    def section(self, audio_source_section: Section) -> Section:
        return audio_source_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_it_plays_the_file_it_is_given(tmp_path: Path) -> None:
    section: Section = {"path": str(tmp_path / "hold.wav")}
    async with FileAudioSourceAdapter().opened(section, context("audio_source")) as source:
        assert source.tracks() == AudioFile(path=str(tmp_path / "hold.wav")).tracks()


def test_it_plays_the_track_shipped_by_default() -> None:
    assert FileAudioSourceAdapter().location({}) == str(DEFAULT_TRACK)


def test_a_setting_it_does_not_know_is_a_problem() -> None:
    assert [problem.detail for problem in FileAudioSourceAdapter().problems({"file": "x"})] == ["file"]


def test_it_is_available_everywhere() -> None:
    assert FileAudioSourceAdapter().available()
