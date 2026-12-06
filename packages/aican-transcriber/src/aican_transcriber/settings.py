from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "faster_whisper"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "speech_recognition",
    "description": (
        "What transcribes your sentences. The settings of one adapter live in the table named after it, "
        "such as [speech_recognition.faster_whisper], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the speech recognizer adapter, as its package registers it in the entry point group "
                "aican.transcribers. Changing it, or its table, rebuilds the recognizer while the old "
                "one keeps transcribing."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
