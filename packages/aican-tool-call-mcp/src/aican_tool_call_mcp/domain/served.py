from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, TypeIs

from aican_tool_call.ports import Done, Failed

if TYPE_CHECKING:
    from collections.abc import Mapping

    from aican_tool_call.ports import Action, Outcome

KIND: Final = "mcp-tool"
LONGEST_REASON: Final = 200


@dataclass(frozen=True, slots=True, kw_only=True)
class Served:
    name: str
    command: str
    args: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Offered:
    name: str
    parameters: Mapping[str, object]


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def _texts(value: object) -> tuple[str, ...] | None:
    if not _is_list(value):
        return None
    texts = tuple(each for each in value if isinstance(each, str))
    return texts if len(texts) == len(value) else None


def served_by(action: Action) -> Served | None:
    name, command, args = action.get("name"), action.get("command"), _texts(action.get("args"))
    if action.get("kind") != KIND or not isinstance(name, str) or not isinstance(command, str) or args is None:
        return None
    return Served(name=name, command=command, args=args)


def unaccepted(accepted: Offered, offered: tuple[Offered, ...]) -> Failed | None:
    if accepted in offered:
        return None
    return Failed(reason=f"its server no longer offers {accepted.name} as it was accepted: draw its sheet up again")


def outcome_of(name: str, texts: tuple[str, ...], *, failed: bool) -> Outcome:
    if not failed:
        return Done(value=None)
    said = " ".join(" ".join(texts).split())[:LONGEST_REASON]
    return Failed(reason=f"{name} failed: {said}" if said else f"{name} failed")
