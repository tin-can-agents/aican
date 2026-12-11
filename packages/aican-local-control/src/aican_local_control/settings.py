from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "dbus"
DEFAULT_UNINTERRUPTIBLE_FOR: Final = 3.0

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
        "uninterruptible": {
            "type": "array",
            "items": {"type": "string"},
            "uniqueItems": True,
            "description": (
                "The kinds of `notifications` whose sentence goes on when you speak over it, such as an alarm or a "
                "warning before an irreversible action; none by default. What you say meanwhile is heard as usual."
            ),
        },
        "uninterruptible_for": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": DEFAULT_UNINTERRUPTIBLE_FOR,
            "description": (
                "The seconds for which such a sentence cannot be cut by your words, counted from its start: "
                "what it still holds past them is cut as any other sentence is."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
