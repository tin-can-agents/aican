from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Voicing:
    volume_threshold: float
    probability: float


def is_probable(voicing: Voicing, *, probability: float) -> bool:
    return probability >= voicing.probability


def is_loud(voicing: Voicing, *, volume: float) -> bool:
    return volume >= voicing.volume_threshold
