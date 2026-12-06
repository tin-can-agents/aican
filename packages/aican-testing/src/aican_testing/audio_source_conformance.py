import time
from collections.abc import Mapping
from itertools import islice
from typing import TYPE_CHECKING, ClassVar, Final, assert_never, cast

import anyio
import pytest
from aican_audio_source.audio import WIDTH, Audio, AudioRefused, AudioUnreadable
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus

if TYPE_CHECKING:
    from aican_audio_source.ports import AudioSource, AudioSourceAdapter

FRAMES: Final = 3
RELATIVE: Final = "no/such/file.wav"


def context() -> Context:
    return Context(brick="audio_source", clock=time.monotonic, publish=Bus(buffer=1).publish)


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


def _broken(frame: bytes | AudioUnreadable) -> list[str]:
    match frame:
        case AudioUnreadable():
            return []
        case pcm if len(pcm) % WIDTH:
            return [f"{len(pcm)} bytes are not whole samples"]
        case _:
            return []


def picked(source: AudioSource) -> list[str]:
    match picking := source.pick():
        case AudioRefused():
            return []
        case Audio(frames=frames):
            return [wrong for frame in islice(frames, FRAMES) for wrong in _broken(frame)]
        case _:
            assert_never(picking)


def found(source: AudioSource) -> list[str]:
    match finding := source.find(RELATIVE):
        case AudioRefused():
            return []
        case Audio():
            return [f"{RELATIVE}, a relative path to nothing, was found"]
        case _:
            assert_never(finding)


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

    async def test_what_is_picked_is_whole_samples_or_a_refusal(
        self, audio_source_adapter: AudioSourceAdapter, audio_source_section: Section
    ) -> None:
        async with audio_source_adapter.opened(audio_source_section, context()) as source:
            if source is not None:
                nothing_wrong(await anyio.to_thread.run_sync(picked, source))

    async def test_a_relative_path_is_refused(
        self, audio_source_adapter: AudioSourceAdapter, audio_source_section: Section
    ) -> None:
        async with audio_source_adapter.opened(audio_source_section, context()) as source:
            if source is not None:
                nothing_wrong(await anyio.to_thread.run_sync(found, source))
