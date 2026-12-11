from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Judgement:
    short_pause: float
    unfinished_silence: float
    threshold: float


def outlasts(unfinished_silence: float, short_pause: float) -> bool:
    return unfinished_silence > short_pause
