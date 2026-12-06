from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "dbus"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "local_control",
    "description": (
        "How your own programs, such as a timer, reach the bridge. The keys below are shared by every adapter; "
        "the settings of one adapter live in the table named after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the local control adapter, as its package registers it in the entry point group "
                "aican.local_controls: `dbus`, the interface `io.github.tin_can_agents.Aican` on your session "
                "bus, or `none`. A change takes effect at the next reload."
            ),
        },
        "notifications": {
            "type": "object",
            "minProperties": 1,
            "additionalProperties": {"type": "number", "exclusiveMinimum": 0},
            "description": (
                "The kinds of notification a program may ask the bridge to say, each with the seconds it may"
                " wait for a pause; after them it is never said, and Claude is told so."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
