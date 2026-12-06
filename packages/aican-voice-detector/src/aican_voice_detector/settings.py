from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "silero"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "voice_activity",
    "description": (
        "What tells voice from noise. The settings of one adapter live in the table named after it, such as "
        "[voice_activity.silero], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the voice detector adapter, as its package registers it in the entry point group "
                "aican.voice_detectors. Changing it, or its table, rebuilds the detector while the old one "
                "keeps listening."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
