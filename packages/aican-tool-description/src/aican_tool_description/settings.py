from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_SOURCES: Final = ("mcp", "openapi", "dbus", "cobra", "argcomplete")

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "command_sheets",
    "description": (
        "Where and how the command sheets of your tools are drawn up, each source in its own way. "
        "The settings of one source live in the table named after it, which only that source reads."
    ),
    "type": "object",
    "properties": {
        "sources": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "uniqueItems": True,
            "default": list(DEFAULT_SOURCES),
            "description": (
                "The sources tried for each tool, in this order, each at most once, as their packages register "
                "them in the entry point group aican.tool_descriptions; the first that lists a command makes the "
                "sheet, and the next ones are not tried."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one source, named after it, which only that source reads.",
    },
}
