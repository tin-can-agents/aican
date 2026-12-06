from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "dbus"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "tool_watch",
    "description": (
        "What tells which of your tools run and which are active, for the orders that name none. Nothing is "
        "watched when no declared tool has a D-Bus command. The settings of one adapter live in the table named "
        "after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the tool watch adapter, as its package registers it in the entry point group "
                "aican.tool_watches. A change takes effect at the next reload."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
