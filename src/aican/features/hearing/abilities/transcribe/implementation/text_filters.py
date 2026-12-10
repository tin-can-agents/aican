from dataclasses import dataclass

from aican.features.hearing.domain.noise import Hallucinations, is_noise


@dataclass(frozen=True, slots=True)
class HallucinationFilter:
    hallucinations: Hallucinations

    def __call__(self, words: str, /) -> str | None:
        return None if is_noise(words, self.hallucinations) else words
