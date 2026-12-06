import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.features.hearing.domain.noise import Hallucinations, is_noise

if TYPE_CHECKING:
    from aican.features.hearing.abilities.transcribe.domain.ports import OwnWords

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HallucinationFilter:
    hallucinations: Hallucinations

    def __call__(self, words: str, /) -> str | None:
        return None if is_noise(words, self.hallucinations) else words


@dataclass(frozen=True, slots=True)
class OwnWordsFilter:
    own_words: OwnWords

    def __call__(self, words: str, /) -> str | None:
        if self.own_words(words):
            logger.info("dropped %r, the bridge's own words heard back", words)
            return None
        return words
