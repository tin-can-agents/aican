import re
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from aican_audio_source.audio import AudioAmbiguous, AudioRefused

if TYPE_CHECKING:
    from collections.abc import Callable

BETWEEN_WORDS: Final = re.compile(r"[\W_]+")


@dataclass(frozen=True, slots=True, kw_only=True)
class Named[T]:
    name: str
    full: str
    what: T


def plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    bare = "".join(letter for letter in decomposed if not unicodedata.combining(letter))
    return " ".join(BETWEEN_WORDS.split(bare)).strip()


def _words(text: str) -> frozenset[str]:
    return frozenset(plain(text).split())


def _matches[T](asked: str, named: tuple[Named[T], ...]) -> tuple[tuple[Named[T], ...], ...]:
    whole, words = plain(asked), _words(asked)
    degrees: tuple[Callable[[Named[T]], bool], ...] = (
        lambda each: plain(each.full) == whole,
        lambda each: plain(each.name) == whole,
        lambda each: words <= _words(each.name),
        lambda each: words <= _words(each.full),
    )
    return tuple(tuple(each for each in named if holds(each)) for holds in degrees)


def named[T](asked: str, among: tuple[Named[T], ...]) -> Named[T] | AudioRefused | AudioAmbiguous:
    found: tuple[Named[T], ...] = next((each for each in _matches(asked, among) if each), ()) if plain(asked) else ()
    match found:
        case ():
            return AudioRefused(reason=f"nothing is named {asked}")
        case (one,):
            return one
        case several:
            return AudioAmbiguous(names=tuple(each.full for each in several))
