from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican_echo_filter_rapidfuzz.own_words import EchoRules, Saying, is_echo, remember

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican_echo_filter_rapidfuzz.own_words import Likeness


@dataclass(slots=True, kw_only=True)
class RecentSayings:
    likeness: Likeness
    rules: EchoRules
    clock: Callable[[], float]
    recent: tuple[Saying, ...] = ()

    def said(self, sentence: str, at: float, /) -> None:
        self.recent = remember(self.recent, Saying(sentence=sentence, at=at), self.rules)

    def echoes(self, words: str, /) -> bool:
        return is_echo(words, self.recent, self.clock(), self.rules, self.likeness)
