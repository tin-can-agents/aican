import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aican.features.understanding.domain.meaning import Meaning, Route, TooFewWords, certain, meaning_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican.features.understanding.abilities.understand.domain.ports import Flag, Scores

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)
class Understanding:
    scores: Scores
    routes: tuple[Route, ...]
    written: Callable[[], bool]
    last: tuple[str, Meaning] | None = None

    def __call__(self, words: str) -> Meaning:
        if self.last is not None and self.last[0] == words:
            return self.last[1]
        text = words.strip()
        checked = certain(meaning_of(self.scores(text), self.routes), self.routes, text)
        if self.written():
            self._log(words, checked)
        meaning = checked.meaning if isinstance(checked, TooFewWords) else checked
        self.last = (words, meaning)
        return meaning

    def _log(self, words: str, checked: Meaning | TooFewWords) -> None:
        match checked:
            case TooFewWords(route=route, words=held, least=least, meaning=meaning):
                logger.info(
                    "understood %r as nothing (%.2f): %s asks at least %d words, it holds %d",
                    words,
                    meaning.score,
                    route,
                    least,
                    held,
                )
            case meaning:
                name = "nothing" if meaning.route is None else self.routes[meaning.route].name
                logger.info("understood %r as %s (%.2f)", words, name, meaning.score)

    def reroute(self, routes: tuple[Route, ...]) -> None:
        self.routes = routes
        self.last = None


def follow(flag: Flag, meaning: Meaning) -> None:
    if meaning.stops:
        flag.hoist()
        logger.info("stop asked: tools refused until the next message")
    elif flag.lower():
        logger.info("stop lifted by a new message")
