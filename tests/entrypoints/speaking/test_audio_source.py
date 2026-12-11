import time

import pytest
from aican_audio_source.audio import AudioRefused
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus

from aican.configuration.settings import ClipsSourceSettings, HoldMusicSettings
from aican.entrypoints.speaking.audio_source import (
    NoClips,
    adapter_of,
    location_of,
    opened_clips,
    opened_source,
    section_of,
)

pytestmark = pytest.mark.anyio


def context() -> Context:
    return Context(brick="audio_source", clock=time.monotonic, publish=Bus(buffer=1).publish)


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


async def test_clips_with_no_audio_source_refuse_every_file() -> None:
    settings = ClipsSourceSettings.model_validate({"adapter": "none"})
    async with opened_clips(settings, context()) as source:
        assert source == NoClips()


async def test_clips_read_the_source_the_adapter_gives() -> None:
    settings = ClipsSourceSettings.model_validate({"adapter": "folder", "folder": {"directories": ["/clips"]}})
    async with opened_clips(settings, context()) as source:
        assert source != NoClips()


def test_clips_with_no_audio_source_say_why_a_file_is_refused() -> None:
    assert NoClips().find("/clips/a.wav") == AudioRefused(
        reason="/clips/a.wav cannot be played: the clips have no audio source"
    )


def test_clips_with_no_audio_source_pick_nothing() -> None:
    assert NoClips().pick() == AudioRefused(reason="the clips have no audio source")
