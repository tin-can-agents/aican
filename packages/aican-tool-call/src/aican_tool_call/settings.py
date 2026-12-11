from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTERS: Final = ("dbus", "mcp", "argv")

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "tool_calls",
    "description": (
        "What carries your direct orders to your tools. "
        "The settings of one adapter live in the table named after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapters": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "uniqueItems": True,
            "default": list(DEFAULT_ADAPTERS),
            "description": (
                "The adapters that run the commands of your tools, each at most once, as their packages register "
                "them in the entry point group aican.tool_calls: the first that runs a command runs it, and one "
                "that runs none of your accepted commands starts nothing. A change takes effect at the next reload, "
                "but for the commands a new adapter would run, which need a restart."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
