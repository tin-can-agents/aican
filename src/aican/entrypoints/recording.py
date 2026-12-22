import math
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import anyio
from aican_recording.discovery import recording_adapter
from aican_recording.ports import Sound as KeptSound
from aican_recording.ports import Stream as KeptStream
from aican_recording.ports import Take as KeptTake
from aican_recording.settings import JITTER, RETENTION

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import published
from aican.features.recording.abilities.record.implementation.record import Recorder, Tap, record
from aican.features.recording.domain.take import Cut, Sound, Stream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from aican_kernel.adapter import Publish
    from aican_recording.ports import Takes

    from aican.configuration.settings import RecordingSettings
    from aican.features.recording.abilities.record.domain.ports import Audio
    from aican.features.recording.domain.take import Take

RECORDING: Final = "recording"


@dataclass(frozen=True, slots=True, kw_only=True)
class Taps:
    heard: Callable[[Audio], None]
    played: Callable[[Audio], None]


def _kept_nowhere(_audio: Audio, /) -> None:
    return None


UNRECORDED: Final = Taps(heard=_kept_nowhere, played=_kept_nowhere)


@dataclass(frozen=True, slots=True)
class _Stored:
    takes: Takes

    async def keep(self, take: Take, /) -> None:
        await self.takes.keep(
            KeptTake(
                stream=KeptStream(take.stream.value),
                start=take.start,
                sounds=tuple(KeptSound(pcm=sound.pcm, at=sound.at) for sound in take.sounds),
            )
        )


@asynccontextmanager
async def _recording(takes: Takes, settings: RecordingSettings, clock: Callable[[], float]) -> AsyncGenerator[Taps]:
    sounds_in, sounds_out = anyio.create_memory_object_stream[Sound](math.inf)
    recorder = Recorder(
        takes=_Stored(takes), cut=Cut(silence=settings.silence, longest=settings.longest), patience=settings.patience
    )

    def tap(stream: Stream) -> Callable[[Audio], None]:
        wanted = KeptStream(stream.value) in takes.streams
        return Tap(stream=stream, sounds=sounds_in) if wanted else _kept_nowhere

    with sounds_in, sounds_out:
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(record, recorder, sounds_out, clock)
            try:
                yield Taps(heard=tap(Stream.HEARD), played=tap(Stream.PLAYED))
            finally:
                sounds_in.close()


@asynccontextmanager
async def _entered(settings: RecordingSettings, publish: Publish, clock: Callable[[], float]) -> AsyncGenerator[Taps]:
    adapter = adapter_of(recording_adapter, settings, "recording")
    shared = cast("dict[str, object]", settings.model_dump(include={RETENTION, JITTER}))
    section = {**section_of(settings), **shared}
    async with adapter.opened(section, context_of(RECORDING, publish, lambda: section)) as takes:
        if takes is None:
            yield UNRECORDED
            return
        async with _recording(takes, settings, clock) as taps:
            yield taps


@asynccontextmanager
async def opened_recording(
    settings: RecordingSettings, publish: Publish, clock: Callable[[], float] = anyio.current_time
) -> AsyncGenerator[Taps]:
    async with published(RECORDING, _entered(settings, publish, clock), publish) as taps:
        yield taps
