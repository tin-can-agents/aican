import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.configuration.reload import kept
from aican.configuration.telemetry import run_attributes
from aican.entrypoints.recording import RECORDING, UNRECORDED, opened_recording
from aican.entrypoints.telemetry import opened_telemetry, told
from aican.features.conversation.domain.turn_trace import AudioStalled

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.bus import Bus
    from aican_telemetry_sink.ports import Telemetry as Sink
    from aican_transport.received import Frame

    from aican.configuration.settings import Settings
    from aican.entrypoints.lifecycle import Switched
    from aican.entrypoints.recording import Taps
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Telemetry
    from aican.features.conversation.domain.turn_trace import Report
    from aican.features.speaking.abilities.mix.domain.played import Played

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class Recorded:
    switch: Switched[Taps]
    suspended: bool = False

    def _taps(self) -> Taps:
        return UNRECORDED if self.suspended else self.switch.current

    def heard(self, frames: Callable[[Frame], Awaitable[None]]) -> Callable[[Frame], Awaitable[None]]:
        async def tapped(frame: Frame) -> None:
            self._taps().heard(frame)
            await frames(frame)

        return tapped

    def played(self, played: Played, /) -> None:
        self._taps().played(played)


async def rebuilt_telemetry(
    telemetry: Reporting, before: tuple[Settings, RunTold], after: tuple[Settings, RunTold], bus: Bus
) -> Settings:
    (running, told), (settings, said) = before, after
    was = (running.telemetry, attributes_of(running, told))
    if was == (settings.telemetry, attributes_of(settings, said)):
        return settings
    try:
        await telemetry.switch.switch(telemetry_opened(settings, said, bus))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the telemetry is kept, the new one could not start: %s", error)
        return kept(settings, running, "telemetry")
    return settings


async def rebuilt_recording(recording: Recorded, running: Settings, settings: Settings, bus: Bus) -> Settings:
    if running.recording == settings.recording:
        return settings
    try:
        await recording.switch.switch(opened_recording(settings.recording, bus.publish))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the recording is kept, the new one could not start: %s", error)
        return kept(settings, running, RECORDING)
    logger.info("recording rebuilt: %s", settings.recording.adapter)
    return settings


def stalls_told(telemetry: Telemetry) -> Callable[[float], None]:
    def stalled(waited: float) -> None:
        telemetry(AudioStalled(waited=waited))

    return stalled


@dataclass(frozen=True, slots=True, kw_only=True)
class Reporting:
    switch: Switched[Sink]

    def __call__(self, report: Report, /) -> None:
        self.switch.current(told(report))


@dataclass(frozen=True, slots=True, kw_only=True)
class RunTold:
    hearing: Mapping[str, str | float | bool]
    speech: Mapping[str, str]
    assistant: Mapping[str, str]


def attributes_of(settings: Settings, said: RunTold) -> Mapping[str, str | float | bool]:
    return run_attributes(settings, hearing=said.hearing, speech=said.speech, assistant=said.assistant)


def telemetry_opened(settings: Settings, said: RunTold, bus: Bus) -> AbstractAsyncContextManager[Sink]:
    return opened_telemetry(settings.telemetry, attributes_of(settings, said), bus.publish)
