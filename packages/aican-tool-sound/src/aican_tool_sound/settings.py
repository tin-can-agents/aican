from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "pipewire"
HELD: Final = 0.2

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "tool_sound",
    "description": (
        "What brings the sound of your own programs into the call. The keys below are shared by every "
        "adapter; the settings of one adapter live in the table named after it, such as "
        "[tool_sound.pipewire], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the tool sound adapter, as its package registers it in the entry point group "
                "aican.tool_sounds."
            ),
        },
        "held": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": HELD,
            "description": (
                "The most of that sound held ahead, in seconds; beyond, the oldest is dropped, so the sound "
                "never drifts late."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
