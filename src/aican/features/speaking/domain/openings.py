import re
from typing import TYPE_CHECKING, Final

from aican.features.speaking.domain.text_stages import Trimmed

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

OPENING_ACKNOWLEDGEMENT: Final = "opening acknowledgement"
LEADING: Final = r"[\s\N{INVERTED EXCLAMATION MARK}\N{INVERTED QUESTION MARK}]*"
ENDINGS: Final = r"[,.!:;\N{EM DASH}\N{EN DASH}\N{ARABIC COMMA}\N{DEVANAGARI DANDA}]+"
APOSTROPHES: Final = "['\N{RIGHT SINGLE QUOTATION MARK}]"


def _phrase(phrase: str) -> str:
    return re.sub(APOSTROPHES, lambda _: APOSTROPHES, re.escape(phrase))


def _either(phrases: Iterable[str]) -> str:
    return "|".join(_phrase(phrase) for phrase in phrases)


def _opening(openings: Iterable[str], conjunctions: Iterable[str]) -> re.Pattern[str]:
    return re.compile(
        rf"{LEADING}(?:{_either(openings)}){ENDINGS}\s*(?:(?:{_either(conjunctions)})(?:\s+|$))?",
        re.IGNORECASE,
    )


def _capitalised(text: str) -> str:
    first = text[:1].upper()
    return first + text[1:] if len(first) == 1 else text


def without_opening(text: str, /, *, openings: Sequence[str], conjunctions: Sequence[str]) -> str | Trimmed:
    found = _opening(openings, conjunctions).match(text) if openings else None
    if found is None or not text[found.end() :]:
        return text
    return Trimmed(
        kept=_capitalised(text[found.end() :]),
        removed=found.group().strip(),
        reason=OPENING_ACKNOWLEDGEMENT,
    )
