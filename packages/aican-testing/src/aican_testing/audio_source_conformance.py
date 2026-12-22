import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, ClassVar, Final, cast

import anyio
import pytest
from aican_audio_source.audio import AudioAmbiguous, AudioRefused
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus

if TYPE_CHECKING:
    from aican_audio_source.audio import Tracks
    from aican_audio_source.ports import AudioSource, AudioSourceAdapter

NOWHERE: Final = "/no/such/place/zyx-nothing-bears-this-name.wav"


def context(section: Section) -> Context:
    return Context(brick="audio_source", clock=time.monotonic, publish=Bus(buffer=1).publish, section=lambda: section)


def nothing_wrong(wrongs: list[str]) -> None:
    if wrongs:
        raise AssertionError("\n".join(wrongs))


def undescribed(adapter: AudioSourceAdapter) -> list[str]:
    properties = adapter.schema.get("properties")
    named: Mapping[str, object] = cast("Mapping[str, object]", properties) if isinstance(properties, Mapping) else {}
    return [f"the setting {name} has no description" for name, field in named.items() if not _described(field)]


def _described(field: object) -> bool:
    return isinstance(field, Mapping) and bool(cast("Mapping[str, object]", field).get("description"))


def problems(adapter: AudioSourceAdapter, section: Section) -> list[str]:
    return [f"{problem.category.value}: {problem.message} ({problem.detail})" for problem in adapter.problems(section)]


def unplaced(location: str) -> list[str]:
    return [] if location else ["the location is an empty string"]


def _told(refused: AudioRefused) -> list[str]:
    return [] if refused.reason else ["a refusal gives no reason"]


def _played(tracks: Tracks) -> list[str]:
    none = [] if tracks else ["no track is given, rather than a refusal"]
    untitled = ["a track has no title" for track in tracks if not track.title]
    nowhere = [f"{track.title} has no address" for track in tracks if not track.address.location]
    return none + untitled + nowhere


def given(source: AudioSource) -> list[str]:
    match source.tracks():
        case AudioRefused() as refused:
            return _told(refused)
        case tracks:
            return _played(tracks)


def found(source: AudioSource) -> list[str]:
    match source.find(NOWHERE):
        case AudioRefused() as refused:
            return _told(refused)
        case AudioAmbiguous():
            return [f"{NOWHERE}, which names nothing, is ambiguous"]
        case _:
            return [f"{NOWHERE}, which names nothing, was found"]


class AudioSourceConformance:
    pytestmark: ClassVar[list[pytest.MarkDecorator]] = [pytest.mark.anyio]

    def test_every_setting_of_the_adapter_has_a_description(self, audio_source_adapter: AudioSourceAdapter) -> None:
        nothing_wrong(undescribed(audio_source_adapter))

    def test_the_settings_given_raise_no_problem(
        self, audio_source_adapter: AudioSourceAdapter, audio_source_section: Section
    ) -> None:
        nothing_wrong(problems(audio_source_adapter, audio_source_section))

    def test_the_location_is_named(
        self, audio_source_adapter: AudioSourceAdapter, audio_source_section: Section
    ) -> None:
        nothing_wrong(unplaced(audio_source_adapter.location(audio_source_section)))

    async def test_what_is_given_is_tracks_with_an_address_or_a_refusal(
        self, audio_source_adapter: AudioSourceAdapter, audio_source_section: Section
    ) -> None:
        async with audio_source_adapter.opened(audio_source_section, context(audio_source_section)) as source:
            if source is not None:
                nothing_wrong(await anyio.to_thread.run_sync(given, source))

    async def test_what_names_nothing_is_refused(
        self, audio_source_adapter: AudioSourceAdapter, audio_source_section: Section
    ) -> None:
        async with audio_source_adapter.opened(audio_source_section, context(audio_source_section)) as source:
            if source is not None:
                nothing_wrong(await anyio.to_thread.run_sync(found, source))
