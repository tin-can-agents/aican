from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "router"
DEFAULT_FALLBACK: Final = "router"
SENTENCES: Final = "sentences"
PROMPT: Final = "prompt"
WARM_UP: Final = "warm_up"
HANDED: Final = frozenset({SENTENCES, PROMPT, WARM_UP})

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "acknowledgement",
    "description": (
        "What says the short acknowledgement after your words. The keys below are shared by every adapter; the "
        "settings of one adapter live in the table named after it, such as [acknowledgement.claude_code], which "
        "only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the acknowledgement adapter, as its package registers it in the entry point group "
                "aican.acknowledgements: `router`, the sentences of the language chosen by the routes of their "
                "meaning (ADR-010), or `claude_code`, a short sentence written by a Claude model (ADR-057)."
            ),
        },
        "fallback": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_FALLBACK,
            "description": (
                "Name of the acknowledgement adapter the chosen one falls back on when it has nothing to say in "
                "time; opened only when it is not the chosen one."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
