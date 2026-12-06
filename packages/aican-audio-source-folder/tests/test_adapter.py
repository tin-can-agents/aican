import wave
from pathlib import Path

import pytest
from aican_audio_source.audio import Audio
from aican_audio_source_folder.adapter import FolderAudioSourceAdapter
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


class TestFolderAudioSourceConforms(AudioSourceConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> FolderAudioSourceAdapter:
        return FolderAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self, tmp_path: Path) -> Section:
        _ = written(tmp_path / "hold.wav")
        return {"directories": [str(tmp_path)]}


async def test_it_picks_a_file_of_the_folders_it_is_given(tmp_path: Path) -> None:
    _ = written(tmp_path / "hold.wav")
    async with FolderAudioSourceAdapter().opened({"directories": [str(tmp_path)]}, context()) as source:
        assert source is not None
        picked = source.pick()
        assert isinstance(picked, Audio)
        assert picked.name == "hold.wav"


async def test_it_finds_a_file_of_the_folders_by_its_path(tmp_path: Path) -> None:
    clip = written(tmp_path / "clip.wav")
    async with FolderAudioSourceAdapter().opened({"directories": [str(tmp_path)]}, context()) as source:
        assert source is not None
        assert isinstance(source.find(str(clip)), Audio)


def test_it_says_the_folders_it_reads_from() -> None:
    assert FolderAudioSourceAdapter().location({"directories": ["/music", "/clips"]}) == "/music, /clips"


def test_a_leading_tilde_stands_for_the_home_directory() -> None:
    assert FolderAudioSourceAdapter().location({"directories": ["~/clips"]}) == str(Path.home() / "clips")


def test_no_folder_is_a_problem() -> None:
    assert [problem.detail for problem in FolderAudioSourceAdapter().problems({"directories": []})] == ["directories"]


def test_a_missing_setting_is_a_problem() -> None:
    assert [problem.detail for problem in FolderAudioSourceAdapter().problems({})] == ["directories"]


def test_it_is_available_everywhere() -> None:
    assert FolderAudioSourceAdapter().available()
