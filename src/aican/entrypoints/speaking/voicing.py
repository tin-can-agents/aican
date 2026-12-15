import logging
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final

from aican.configuration.reload import kept_voice, voice_changed
from aican.entrypoints.lifecycle import Refusal, Switched, draining_of, switched
from aican.entrypoints.speaking.speech import Revoicing, Voices, opened_speech
from aican.entrypoints.understanding.acknowledging import AcknowledgementKit, acknowledgement_opened
from aican.features.speaking.abilities.announce.domain.confirmations import Confirmation, Confirmations
from aican.features.speaking.abilities.announce.domain.wording import Wording
from aican.features.speaking.abilities.announce.implementation.announce import Announcements

if TYPE_CHECKING:
    from contextlib import AsyncExitStack

    from aican_acknowledgement.ports import Acknowledgement
    from aican_kernel.bus import Bus
    from anyio.abc import TaskGroup

    from aican.configuration.language import LanguagePack
    from aican.configuration.settings import Settings
    from aican.entrypoints.speaking.effects import EffectedRecordings
    from aican.features.speaking.domain.text_stages import TextStage

logger = logging.getLogger(__name__)


VOICE: Final = "voice"


def wording_of(language: LanguagePack) -> Wording:
    announcements = language.announcements
    return Wording(
        none_at_work=announcements.none_at_work,
        at_work=announcements.at_work,
        many_at_work=announcements.many_at_work,
        voice_lost=language.voice_lost,
        voice_starting=language.voice_starting,
        voice_failed=language.voice_failed,
        transport_changed=language.transport_changed,
        transport_failed=language.transport_failed,
        agent_failed=language.agent_failed,
        confirmations=Confirmations(
            general=language.confirmations.general,
            by_order={
                order: Confirmation(sentence=each.sentence, on_channel=each.on_channel, at_limit=each.at_limit)
                for order, each in language.confirmations.orders.items()
            },
        ),
    )


@dataclass(slots=True, kw_only=True)
class AfterTheAgent:
    voices: Voices
    revoicing: Revoicing
    announcements: Announcements
    recordings: EffectedRecordings
    stages: tuple[TextStage, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Spoken:
    voices: Voices
    announcements: Announcements
    acknowledging: Switched[Acknowledgement]


async def entered_speakers(
    adapters: AsyncExitStack, settings: Settings, opened: AcknowledgementKit, bus: Bus
) -> Spoken:
    voices = opened.voices
    announcements = Announcements(wording=wording_of(opened.language))
    await announcements.recall(voices.engine)
    _ = await adapters.enter_async_context(voices.following(announcements.prepare))
    acknowledging = await adapters.enter_async_context(
        switched(acknowledgement_opened(settings, opened, bus), draining_of(settings, "acknowledgement"))
    )
    return Spoken(voices=voices, announcements=announcements, acknowledging=acknowledging)


async def rebuilt_voice(
    revoicing: Revoicing, language: LanguagePack, change: tuple[Settings, Settings], bus: Bus, tasks: TaskGroup
) -> tuple[Settings, bool]:
    running, settings = change
    if not voice_changed(running, settings):
        return settings, False
    opening = partial(opened_speech, settings, language)
    match await revoicing.tried(opening, bus.publish, tasks):
        case Refusal(reason=reason):
            logger.warning("the voice is kept, the new one cannot speak: %s", reason)
            return kept_voice(settings, running=running), False
        case swapped:
            return settings, swapped
