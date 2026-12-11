import re
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

_DEFAULT: Final = "system"
_SPECIAL: Final = re.compile(r"([.\[\]()*+?{}|^$\\])")


@dataclass(frozen=True, slots=True, kw_only=True)
class Wanted:
    capture: str | None
    playback: str | None
    buffer: int
    queue: int


class Change(Enum):
    NONE = "none"
    LOST = "lost"
    ALL_FOUND = "all found"


def pattern(node: str | None) -> str:
    name = _DEFAULT if node is None else _SPECIAL.sub(r"\\\1", node)
    return f"^{name}:"


def suits(port: str, node: str | None, direction: str) -> bool:
    return node is not None or port.startswith(f"{_DEFAULT}:{direction}_")


def absence(node: str | None) -> str:
    return "no default device" if node is None else f"no node named {node}"


def change(known: Mapping[str, bool], direction: str, *, found: bool) -> Change:
    before = known.get(direction, True)
    others = all(there for name, there in known.items() if name != direction)
    if before and not found:
        return Change.LOST
    return Change.ALL_FOUND if found and not before and others else Change.NONE
