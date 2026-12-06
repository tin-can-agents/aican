from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "none"
RETENTION: Final = "retention"
JITTER: Final = "jitter"
DEFAULT_RETENTION: Final = 7
DEFAULT_SILENCE: Final = 1.5
DEFAULT_LONGEST: Final = 300.0
DEFAULT_PATIENCE: Final = 0.5
DEFAULT_JITTER: Final = 0.06

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "recording",
    "description": (
        "What keeps the audio the bridge hears and plays. The keys below are shared by every adapter; the "
        "settings of one adapter live in the table named after it, such as [recording.files], which only that "
        "adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the recording adapter, as its package registers it in the entry point group "
                "aican.recordings: `none`, the default, keeps no audio, `files` writes WAV files."
            ),
        },
        "retention": {
            "anyOf": [{"type": "integer", "exclusiveMinimum": 0}, {"const": "forever"}],
            "default": DEFAULT_RETENTION,
            "description": (
                "How many days of recordings are kept, the oldest day being deleted once a take of a later "
                'one is kept, counted as the days of the log are; `"forever"` deletes none.'
            ),
        },
        "silence": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": DEFAULT_SILENCE,
            "description": "The seconds without a sound of its stream after which a take ends.",
        },
        "longest": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": DEFAULT_LONGEST,
            "description": (
                "The most seconds a take lasts, so that a phone transmitting without pause does not make one "
                "take of a whole session, held in memory."
            ),
        },
        "patience": {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": DEFAULT_PATIENCE,
            "description": (
                "How often, in seconds, the recording checks whether a take is over while no sound comes; a "
                "take ends at most this much after its silence."
            ),
        },
        "jitter": {
            "type": "number",
            "minimum": 0,
            "default": DEFAULT_JITTER,
            "description": (
                "The seconds a sound may come late and still follow the previous one in the file; a later "
                "sound is laid at its moment, the silence before it filled, so that the wandering of packets "
                "adds no clicks."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
