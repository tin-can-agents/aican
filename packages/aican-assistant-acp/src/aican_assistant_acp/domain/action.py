from dataclasses import dataclass
from typing import Final

SEARCH: Final = "search"
FETCH: Final = "fetch"
OTHER: Final = "other"
SHOWN: Final = frozenset({"read", "edit", "delete", "move", "think", "switch_mode", OTHER})


@dataclass(frozen=True, slots=True, kw_only=True)
class Hidden:
    command: str
    search: str
    web: str


def shown_action(title: str, kind: str | None, hidden: Hidden) -> str:
    if kind in SHOWN:
        return title
    if kind == FETCH:
        return hidden.web
    return hidden.search if kind == SEARCH else hidden.command
