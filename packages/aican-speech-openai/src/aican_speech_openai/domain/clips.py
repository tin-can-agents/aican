import re
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

CLIP_NAME: Final = re.compile(r"[0-9a-f]{64}\.pcm")
SUFFIX: Final = ".pcm"


def keyed(key: str, sentence: str) -> str:
    return f"{key}\n{sentence}"


def clip_name(digest: str) -> str:
    return f"{digest}{SUFFIX}"


def stale(names: Iterable[str], asked: frozenset[str]) -> tuple[str, ...]:
    return tuple(sorted(name for name in names if CLIP_NAME.fullmatch(name) and name not in asked))
