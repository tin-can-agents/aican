import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

from aican.features.speaking.abilities.announce.domain.confirmations import confirmation_for
from aican.features.speaking.abilities.announce.domain.wording import Wording, every_sentence, sentence_for

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aican.features.speaking.abilities.announce.domain.ports import Recalled, Voice

logger = logging.getLogger(__name__)

CACHE: Final = "announcements"


@dataclass(slots=True, kw_only=True)
class Announcements:
    wording: Wording
    voices: dict[str, dict[str, bytes]] = field(default_factory=dict)

    async def _voiced(self, voice: Callable[[str], Awaitable[bytes | None]]) -> dict[str, bytes]:
        clips: dict[str, bytes] = {}
        for sentence in every_sentence(self.wording):
            pcm = await voice(sentence)
            if pcm is not None:
                clips[sentence] = pcm
        logger.info("%d announcements ready", len(clips))
        return clips

    async def recall(self, voice: Recalled, /) -> None:
        self.voices[voice.fingerprint] = await self._voiced(voice.cache(CACHE).stored)

    async def prepare(self, voice: Voice, /, *, live: str) -> None:
        cache = voice.cache(CACHE)
        clips = await self._voiced(cache)
        self.voices = {name: kept for name, kept in self.voices.items() if name == live}
        self.voices[voice.fingerprint] = clips
        await cache.prune()

    def spoken_in(self, fingerprint: str, /) -> Spoken:
        return Spoken(announcements=self, fingerprint=fingerprint)


@dataclass(frozen=True, slots=True, kw_only=True)
class Spoken:
    announcements: Announcements
    fingerprint: str

    def __call__(self, at_work: int) -> tuple[str, bytes] | None:
        sentence = sentence_for(self.announcements.wording, at_work)
        if sentence is None:
            return None
        return self._clip(sentence)

    def voice_lost(self) -> tuple[str, bytes] | None:
        return self._clip(self.announcements.wording.voice_lost)

    def voice_starting(self) -> tuple[str, bytes] | None:
        return self._clip(self.announcements.wording.voice_starting)

    def voice_failed(self) -> tuple[str, bytes] | None:
        return self._clip(self.announcements.wording.voice_failed)

    def transport_changed(self) -> tuple[str, bytes] | None:
        return self._clip(self.announcements.wording.transport_changed)

    def transport_failed(self) -> tuple[str, bytes] | None:
        return self._clip(self.announcements.wording.transport_failed)

    def agent_failed(self) -> tuple[str, bytes] | None:
        return self._clip(self.announcements.wording.agent_failed)

    def order_done(self, order: str | None, channel: str | None, /, *, at_limit: bool) -> tuple[str, bytes] | None:
        confirmations = self.announcements.wording.confirmations
        return self._clip(confirmation_for(confirmations, order, channel, at_limit=at_limit))

    def _clip(self, sentence: str) -> tuple[str, bytes] | None:
        pcm = self.announcements.voices.get(self.fingerprint, {}).get(sentence)
        return None if pcm is None else (sentence, pcm)
