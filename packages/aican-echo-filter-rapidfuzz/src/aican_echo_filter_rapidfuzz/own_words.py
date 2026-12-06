from dataclasses import dataclass
from typing import Protocol


class Likeness(Protocol):
    def of(self, heard: str, said: str, /) -> float: ...
    def inside(self, heard: str, said: str, /) -> float: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Saying:
    sentence: str
    at: float


@dataclass(frozen=True, slots=True, kw_only=True)
class EchoRules:
    window: float
    fewest_words: int
    likeness: float


def remember(recent: tuple[Saying, ...], saying: Saying, rules: EchoRules) -> tuple[Saying, ...]:
    return (*(each for each in recent if saying.at - each.at <= rules.window), saying)


def _playing(recent: tuple[Saying, ...], now: float, rules: EchoRules) -> tuple[str, ...]:
    return tuple(
        each.sentence
        for each in sorted(recent, key=lambda saying: saying.at)
        if each.at <= now <= each.at + rules.window
    )


def _likeness(heard: str, said: tuple[str, ...], likeness: Likeness) -> float:
    together = " ".join(said)
    return likeness.inside(heard, together) if len(heard) <= len(together) else likeness.of(heard, together)


def is_echo(heard: str, recent: tuple[Saying, ...], now: float, rules: EchoRules, likeness: Likeness) -> bool:
    said = _playing(recent, now, rules)
    if len(heard.split()) < rules.fewest_words:
        return any(likeness.of(heard, each) >= rules.likeness for each in said)
    return _likeness(heard, said, likeness) >= rules.likeness
