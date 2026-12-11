from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

SCHEMA: Final[Mapping[str, object]] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "mcp",
    "description": "The settings of the tool server over MCP: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
