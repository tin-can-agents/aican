from dataclasses import dataclass
from typing import Final

SEARCH: Final = "search"
OTHER: Final = "other"
SHOWN: Final = frozenset({"read", "edit", "delete", "move", "think", "fetch", "switch_mode", OTHER})


@dataclass(frozen=True, slots=True, kw_only=True)
class Hidden:
    command: str
    search: str


def shown_action(title: str, kind: str | None, hidden: Hidden) -> str:
    if kind in SHOWN:
        return title
    return hidden.search if kind == SEARCH else hidden.command
