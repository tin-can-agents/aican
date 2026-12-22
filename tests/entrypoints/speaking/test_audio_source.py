import time
from dataclasses import dataclass
from pathlib import Path

import pytest
from aican_audio_source import audio as contract
from aican_audio_source.audio import Address, AudioAmbiguous, Track, Tracks
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.settings import ClipsSourceSettings, HoldMusicSettings
from aican.entrypoints.speaking.audio_source import (
    ClipsOf,
    adapter_of,
    location_of,
    opened_clips,
    opened_source,
    section_of,
)
from aican.features.speaking.domain.audio import Audio, AudioRefused

pytestmark = pytest.mark.anyio


def context() -> Context:
    return Context(brick="audio_source", clock=time.monotonic, publish=Bus(buffer=1).publish, section=dict)


def music(adapter: str, **tables: object) -> HoldMusicSettings:
    return HoldMusicSettings.model_validate({"adapter": adapter, **tables})


def test_an_adapter_no_package_registers_is_not_found() -> None:
    with pytest.raises(LookupError, match="the audio source nowhere is not an installed adapter"):
        _ = adapter_of(music("nowhere"))


def test_the_adapter_named_is_the_one_its_package_registers() -> None:
    assert adapter_of(music("none")).location({}) == "no audio"


def test_the_section_of_an_adapter_is_its_table() -> None:
    assert section_of(music("folder", folder={"directories": ["/music"]})) == {"directories": ["/music"]}


def test_an_adapter_without_a_table_has_an_empty_section() -> None:
    assert section_of(music("none")) == {}


def test_the_location_comes_from_the_adapter() -> None:
    assert location_of(music("folder", folder={"directories": ["/music", "/clips"]})) == "/music, /clips"


async def test_an_adapter_that_gives_no_audio_opens_to_nothing() -> None:
    async with opened_source(music("none"), context()) as source:
        assert source is None


async def test_the_adapter_opens_to_its_source() -> None:
    async with opened_source(music("folder", folder={"directories": ["/music"]}), context()) as source:
        assert source is not None


async def test_clips_with_no_audio_source_say_why_a_file_is_refused() -> None:
    settings = ClipsSourceSettings.model_validate({"adapter": "none"})
    async with opened_clips(settings, context()) as clips:
        assert clips.find("/clips/a.wav") == AudioRefused(
            reason="/clips/a.wav cannot be played: the clips have no audio source"
        )


async def test_clips_are_found_in_the_source_the_adapter_gives(tmp_path: Path) -> None:
    (tmp_path / "a.wav").touch()
    settings = ClipsSourceSettings.model_validate({"adapter": "folder", "folder": {"directories": [str(tmp_path)]}})
    async with opened_clips(settings, context()) as clips:
        found = clips.find(str(tmp_path / "a.wav"))
        assert isinstance(found, Audio)


def a_track(title: str) -> Track:
    return Track(title=title, artist=None, address=Address(location=title, shown=title), live=False, timeout=None)


@dataclass(frozen=True)
class Found:
    found: Tracks | contract.AudioRefused | AudioAmbiguous

    def tracks(self) -> Tracks | contract.AudioRefused:
        return contract.AudioRefused(reason="nothing")

    def find(self, _asked: str, /) -> Tracks | contract.AudioRefused | AudioAmbiguous:
        return self.found


@pytest.mark.parametrize(
    ("found", "reason"),
    [
        (contract.AudioRefused(reason="a is not a file"), "a is not a file"),
        (AudioAmbiguous(names=("x/a.wav", "y/a.wav")), "a names several files: x/a.wav, y/a.wav"),
        ((a_track("x"), a_track("y")), "a names 2 files, a clip is one of them"),
    ],
)
def test_a_clip_is_refused_unless_one_file_is_found(
    found: Tracks | contract.AudioRefused | AudioAmbiguous, reason: str
) -> None:
    assert ClipsOf(source=Found(found)).find("a") == AudioRefused(reason=reason)
