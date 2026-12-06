import wave
from pathlib import Path

import pytest
from aican_audio_source.audio import Audio
from aican_audio_source_file.adapter import FileAudioSourceAdapter
from aican_audio_source_file.settings import DEFAULT_TRACK
from aican_kernel.adapter import Section
from aican_testing.audio_source_conformance import AudioSourceConformance, context

pytestmark = pytest.mark.anyio


def written(path: Path) -> Path:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(48000)
        wav.writeframes(bytes(9600))
    return path


class TestFileAudioSourceConforms(AudioSourceConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> FileAudioSourceAdapter:
        return FileAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self, tmp_path: Path) -> Section:
        return {"path": str(written(tmp_path / "hold.wav"))}


async def test_it_picks_the_file_it_is_given(tmp_path: Path) -> None:
    section: Section = {"path": str(written(tmp_path / "hold.wav"))}
    async with FileAudioSourceAdapter().opened(section, context()) as source:
        assert source is not None
        picked = source.pick()
        assert isinstance(picked, Audio)
        assert picked.name == "hold.wav"


def test_the_track_shipped_is_the_default() -> None:
    assert DEFAULT_TRACK.is_file()


def test_it_plays_the_track_shipped_by_default() -> None:
    assert FileAudioSourceAdapter().location({}) == str(DEFAULT_TRACK)


def test_a_setting_it_does_not_know_is_a_problem() -> None:
    assert [problem.detail for problem in FileAudioSourceAdapter().problems({"file": "x"})] == ["file"]


def test_it_is_available_everywhere() -> None:
    assert FileAudioSourceAdapter().available()
