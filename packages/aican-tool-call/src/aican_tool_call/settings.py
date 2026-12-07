from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "dbus"
TIMEOUT: Final = "timeout"
HANDED: Final = frozenset({TIMEOUT})

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "tool_calls",
    "description": (
        "What carries your direct orders to your tools. "
        "The settings of one adapter live in the table named after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the tool call adapter, as its package registers it in the entry point group "
                "aican.tool_calls. A change takes effect at the next reload."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
