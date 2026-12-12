from dataclasses import fields
from typing import TYPE_CHECKING, Final

from aican_transport.capabilities import Capabilities

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_REFERENCE_DELAY: Final = 0.5

LISTENED: Final = (
    "Identifiers of the people the bridge listens to on this transport, as it names them: the hash of a client "
    "certificate with Mumble, the identity of a participant with LiveKit, `microphone` with PipeWire. Empty, the "
    "bridge listens to everyone, and warns at start."
)

REFERENCE_DELAY: Final = (
    "The seconds after it was played that what the bridge plays is handed, as the reference, to the processing of "
    "what it hears on this transport; the rest of the echo's delay is left to the input processor. When the delay "
    "is followed, the delay it starts from."
)

TABLE: Final[Schema] = {
    "type": "object",
    "description": (
        "The settings of one adapter, named after it, which only that adapter reads, but for the keys below, "
        "which every adapter's table holds and the bridge applies."
    ),
    "properties": {
        "listened": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "uniqueItems": True,
            "default": [],
            "description": LISTENED,
        },
        "reference_delay": {
            "type": "number",
            "minimum": 0,
            "default": DEFAULT_REFERENCE_DELAY,
            "description": REFERENCE_DELAY,
        },
    },
}

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "transport",
    "description": (
        "Where the sound comes from and goes back to. The keys below are shared by every transport; "
        "the settings of one adapter live in the table named after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "description": (
                "Name of the transport adapter, as its package registers it in the entry point group "
                "aican.transports. Its settings sit in the table named after it. A reload takes another adapter "
                "among those allowed: awake, the bridge opens it, switches at the end of the sentence it is saying "
                "and keeps the one before if the new one cannot open; asleep, it starts again. Any other change "
                "needs a restart."
            ),
        },
        "allowed": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "uniqueItems": True,
            "description": (
                "Names of the transport adapters the bridge is launched for, each launched as its package declares, "
                "so that a reload can switch to any of them; the adapter chosen is one of them. Absent, only the "
                "adapter chosen. A change is taken at the next start of the bridge or when it next goes to sleep."
            ),
        },
        "distrusted": {
            "type": "array",
            "items": {"enum": [field.name for field in fields(Capabilities)]},
            "uniqueItems": True,
            "default": [],
            "description": (
                "Capabilities the adapter declares and the bridge does not trust, such as cancels_echo: "
                "the bridge then does that work itself, as for an adapter that lacks the capability."
            ),
        },
    },
    "required": ["adapter"],
    "additionalProperties": TABLE,
}
