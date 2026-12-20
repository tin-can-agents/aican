import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio
from aican_kernel.adapter import Context

from aican.configuration.reload import kept
from aican.entrypoints.lifecycle import Switched, published
from aican.entrypoints.understanding.acknowledgement import Opening, bridge_of

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractAsyncContextManager

    from aican_acknowledgement.ports import Acknowledgement
    from aican_kernel.bus import Bus

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings
    from aican.entrypoints.speaking.speech import Voices
    from aican.features.conversation.domain.turn_trace import Report

logger = logging.getLogger(__name__)


ACKNOWLEDGEMENT: Final = "acknowledgement"


async def rebuilt_acknowledgement(
    acknowledging: Switched[Acknowledgement], kit: AcknowledgementKit, running: Settings, settings: Settings, bus: Bus
) -> Settings:
    if running.acknowledgement == settings.acknowledgement:
        return settings
    try:
        await acknowledging.switch(acknowledgement_opened(settings, kit, bus))
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        logger.warning("the acknowledgement is kept, the new one could not start: %s", error)
        return kept(settings, running, "acknowledgement")
    return settings


@dataclass(frozen=True, slots=True, kw_only=True)
class AcknowledgementKit:
    language: LanguagePack
    voices: Voices
    telemetry: Callable[[Report], None]


def acknowledgement_opened(
    settings: Settings, kit: AcknowledgementKit, bus: Bus
) -> AbstractAsyncContextManager[Acknowledgement]:
    opening = Opening(
        settings=settings.acknowledgement,
        language=kit.language,
        bridge=bridge_of(kit.voices, kit.language, kit.telemetry),
        context=Context(brick=ACKNOWLEDGEMENT, clock=anyio.current_time, publish=bus.publish, section=dict),
    )
    return published(ACKNOWLEDGEMENT, opening.opened(), bus.publish)
