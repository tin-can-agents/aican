from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTERS: Final = ("gio", "setsid")

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "tool_launch",
    "description": (
        "What starts the applications of your tools, each adapter in its own way. "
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
                "Names of the tool launch adapters, as their packages register them in the entry point group "
                "aican.tool_launches; the first that runs the launch of a tool starts it. A change takes effect "
                "when the assistant next starts the service of a tool."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
