from typing import TYPE_CHECKING, Final

from aican_tool_call.settings import HANDED

if TYPE_CHECKING:
    from collections.abc import Mapping

SCHEMA: Final[Mapping[str, object]] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "dbus",
    "description": "The settings of the tool calls on the session bus: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


def unknown(section: Mapping[str, object]) -> list[str]:
    return sorted(section.keys() - HANDED)
