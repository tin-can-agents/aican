from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "ffmpeg"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "effects",
    "description": (
        "The effects everything on a channel goes through, one after the other. The key below is shared by every "
        "adapter; the settings of one adapter live in the table named after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the effect adapter, as its package registers it in the entry point group aican.effects."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
