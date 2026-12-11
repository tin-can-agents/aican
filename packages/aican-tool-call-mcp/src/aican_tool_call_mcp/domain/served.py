import functools
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, TypeIs

from aican_tool_call.ports import Failed

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from aican_tool_call.ports import Action

KIND: Final = "mcp-tool"
LONGEST_REASON: Final = 200
HIDDEN: Final = "[secret]"


@dataclass(frozen=True, slots=True, kw_only=True)
class Served:
    name: str
    command: str
    args: tuple[str, ...]
    environment: tuple[str, ...]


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
    environment = _texts(action.get("environment", []))
    if action.get("kind") != KIND or not isinstance(name, str) or not isinstance(command, str):
        return None
    if args is None or environment is None:
        return None
    return Served(name=name, command=command, args=args, environment=environment)


def environment_of(served: Served, variables: Mapping[str, str]) -> dict[str, str] | Failed:
    unset = [name for name in served.environment if not variables.get(name)]
    if unset:
        return Failed(reason=f"not set in the environment of the bridge: {', '.join(unset)}")
    return {name: variables[name] for name in served.environment}


def without(secrets: Iterable[str], text: str) -> str:
    return functools.reduce(lambda said, secret: said.replace(secret, HIDDEN), secrets, text)


def unaccepted(accepted: Offered, offered: tuple[Offered, ...]) -> Failed | None:
    if accepted in offered:
        return None
    return Failed(reason=f"its server no longer offers {accepted.name} as it was accepted: draw its sheet up again")


def failed_with(name: str, text: str) -> Failed:
    said = " ".join(text.split())[:LONGEST_REASON]
    return Failed(reason=f"{name} failed: {said}" if said else f"{name} failed")
