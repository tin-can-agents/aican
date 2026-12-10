from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from mcp import types
from pydantic import ValidationError

from aican.features.control.domain.action import Action, action_of
from aican.features.control.domain.calls import served

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

ACTION: Final = "aican/action"

type Accepts = Callable[[str, Mapping[str, object]], bool]


@dataclass(frozen=True, slots=True, kw_only=True)
class ServedCommand:
    tool: types.Tool
    action: Action


@dataclass(frozen=True, slots=True, kw_only=True)
class StaleSheet:
    alias: str
    missing: str


def _command(tool: types.Tool) -> ServedCommand | None:
    action = action_of((tool.meta or {}).get(ACTION))
    return None if action is None or not served(action) else ServedCommand(tool=tool, action=action)


def _listed(document: str | None) -> tuple[types.Tool, ...]:
    if document is None:
        return ()
    try:
        listing = types.ListToolsResult.model_validate_json(document)
    except ValidationError:
        return ()
    return tuple(listing.tools)


def served_commands(document: str | None, accepts: Accepts) -> tuple[ServedCommand, ...]:
    commands = (_command(tool) for tool in _listed(document) if accepts(tool.name, tool.input_schema))
    return tuple(command for command in commands if command is not None)


def stale_sheet(alias: str, document: str | None) -> StaleSheet | None:
    listed = _listed(document)
    if not listed or any(ACTION in (tool.meta or {}) for tool in listed):
        return None
    return StaleSheet(alias=alias, missing=ACTION)
