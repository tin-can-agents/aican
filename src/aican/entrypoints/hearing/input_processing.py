import logging
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING, Final

import anyio
from aican_input_processor.discovery import input_processor_adapter

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import published
from aican.features.hearing.abilities.listen.domain.echo_delay import Estimate, Following, started
from aican.features.hearing.abilities.listen.domain.reference import NOTHING_PLAYED, Alignment
from aican.features.hearing.abilities.listen.implementation.listen import DelayFollower, ProcessedInput

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager

    from aican_input_processor.ports import DelayEstimator, InputProcessor
    from aican_kernel.adapter import Publish
    from aican_transport.received import Frame

    from aican.configuration.settings import InputProcessingSettings, Settings
    from aican.entrypoints.lifecycle import Switched
    from aican.features.speaking.abilities.mix.domain.played import Played
    from aican.features.speaking.abilities.mix.domain.ports import Reference

logger = logging.getLogger(__name__)

INPUT_PROCESSING: Final = "input_processing"

type Heard = Callable[[Frame], Awaitable[None]]


def opened_input_processor(
    settings: InputProcessingSettings, publish: Publish
) -> AbstractAsyncContextManager[InputProcessor | None]:
    adapter = adapter_of(input_processor_adapter, settings, "input processor")
    opening = adapter.opened(section_of(settings), context_of(INPUT_PROCESSING, publish, partial(section_of, settings)))
    return published(INPUT_PROCESSING, opening, publish)


@dataclass(frozen=True, slots=True)
class Aligning:
    settings: InputProcessingSettings
    delay: float


def aligning_of(settings: Settings) -> Aligning:
    return Aligning(settings=settings.input_processing, delay=settings.transport.chosen_table().reference_delay)


def alignment(aligning: Aligning, rate: int, *, followed: bool) -> Alignment:
    settings = aligning.settings
    history = settings.follow.window + settings.follow.longest if followed else 0.0
    return Alignment(rate=rate, delay=aligning.delay, jitter=settings.jitter, history=history)


def following(settings: InputProcessingSettings) -> Following:
    return Following(
        strength=settings.follow.strength, agreement=settings.follow.agreement, longest=settings.follow.longest
    )


@dataclass(frozen=True, slots=True)
class Estimating:
    estimator: DelayEstimator

    def __call__(self, heard: bytes, played: bytes, /) -> Estimate | None:
        estimate = self.estimator(heard, played)
        return None if estimate is None else Estimate(delay=estimate.delay, strength=estimate.strength)


class Processing:
    def __init__(self, switch: Switched[InputProcessor | None], aligning: Aligning, rate: int) -> None:
        self.switch: Switched[InputProcessor | None] = switch
        self.rate: int = rate
        self.every: float = aligning.settings.follow.every
        self.processing: ProcessedInput = ProcessedInput(
            stage=self._stage, alignment=alignment(aligning, rate, followed=False)
        )
        self.follower: DelayFollower | None = None
        self.apply(aligning)

    def _stage(self, heard: bytes, reference: bytes, /) -> bytes:
        processor = self.switch.current
        return heard if processor is None else processor(heard, reference)

    def heard(self, frames: Heard) -> Heard:
        async def processed(frame: Frame) -> None:
            await frames(frame if self.switch.current is None else replace(frame, pcm=self.processing(frame)))

        return processed

    def played(self, kept: Reference) -> Reference:
        def both(played: Played, /) -> None:
            kept(played)
            if self.switch.current is not None:
                self.processing.played(played)

        return both

    def apply(self, aligning: Aligning) -> None:
        processor = self.switch.current
        settings = aligning.settings
        self.every = settings.follow.every
        if processor is None:
            self.processing.timeline = NOTHING_PLAYED
        if processor is None or processor.estimator is None:
            self.follower = None
            self.processing.retune(alignment(aligning, self.rate, followed=False))
            return
        laid = alignment(aligning, self.rate, followed=True)
        if self.follower is None:
            self.processing.retune(laid)
            start = aligning.delay + processor.lead
            logger.info("the delay of the echo is followed from %.0f ms", start * 1000)
            self.follower = DelayFollower(
                processing=self.processing,
                estimator=Estimating(processor.estimator),
                rules=following(settings),
                window=settings.follow.window,
                lead=processor.lead,
                state=started(start),
            )
            return
        self.follower.estimator = Estimating(processor.estimator)
        self.follower.retune(
            rules=following(settings), window=settings.follow.window, lead=processor.lead, alignment=laid
        )

    def restart(self, aligning: Aligning) -> None:
        self.processing.timeline = NOTHING_PLAYED
        self.follower = None
        self.apply(aligning)

    async def follow(self) -> None:
        while True:
            await anyio.sleep(self.every)
            if self.follower is not None:
                await self.follower.estimate()

    async def reload(self, running: InputProcessingSettings, loaded: Aligning, publish: Publish) -> bool:
        if (running.adapter, running.tables()) != (loaded.settings.adapter, loaded.settings.tables()):
            try:
                await self.switch.switch(opened_input_processor(loaded.settings, publish))
            except (LookupError, OSError, RuntimeError, ValueError) as error:
                logger.warning("the input processor is kept, the new one could not start: %s", error)
                return False
            logger.info("input processor rebuilt: %s", loaded.settings.adapter)
        self.apply(loaded)
        return True
