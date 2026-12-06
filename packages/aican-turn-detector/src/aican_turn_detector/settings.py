from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "silence"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "end_of_turn",
    "description": (
        "What ends a sentence. The keys below are shared by every turn detector; the settings of one adapter "
        "live in the table named after it, such as [end_of_turn.smart_turn], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the turn detector adapter, as its package registers it in the entry point group "
                "aican.turn_detectors. Changing it, or its table, rebuilds the detector while the old one "
                "keeps judging."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
