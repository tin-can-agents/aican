from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "openai"
GAIN: Final = "gain"
CACHE_DIRECTORY: Final = "cache_directory"
LANGUAGE_VOICE: Final = "language_voice"
POST_PROCESSING: Final = "post_processing"
PROBE_SENTENCE: Final = "probe_sentence"
HANDED: Final = frozenset({GAIN, CACHE_DIRECTORY, LANGUAGE_VOICE, POST_PROCESSING, PROBE_SENTENCE})

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "speech_synthesis",
    "description": (
        "What voices the replies. The keys below are shared by every adapter; the settings of one "
        "adapter live in the table named after it, such as [speech_synthesis.openai], which only that "
        "adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the speech adapter, as its package registers it in the entry point group aican.speeches."
            ),
        },
        GAIN: {
            "type": "number",
            "default": 1.0,
            "description": "Loudness of the speech; values above 1 raise it without clipping.",
        },
        CACHE_DIRECTORY: {
            "type": "string",
            "description": (
                "Where the voiced acknowledgements and announcements are kept between starts; once they are "
                "recorded, the clips this start did not ask for are removed; deleting it voices them again."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
