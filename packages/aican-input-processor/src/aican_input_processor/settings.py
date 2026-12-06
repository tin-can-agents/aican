from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "none"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "input_processing",
    "description": (
        "What processes the sound heard before voice detection. The keys below are shared by every adapter and "
        "applied by the bridge; the settings of one adapter live in the table named after it, such as "
        "[input_processing.livekit], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the input processor adapter, as its package registers it in the entry point group "
                "aican.input_processors: `none`, which hands what is heard to voice detection as it is, or "
                "`livekit`, which cancels the echo. Changing it, or its table, rebuilds the processor while the "
                "old one keeps processing."
            ),
        },
        "reference_delay": {
            "type": "number",
            "minimum": 0,
            "default": 0.5,
            "description": (
                "The seconds after it was played that what the bridge plays is handed, as the reference, to the "
                "processing of what it hears; the rest of the echo's delay is left to the adapter. When the delay "
                "is followed, the delay it starts from."
            ),
        },
        "jitter": {
            "type": "number",
            "minimum": 0,
            "default": 0.06,
            "description": (
                "The seconds a sound heard or played may come late and still follow the previous one when both "
                "are laid on the bridge's clock, as the recording lays them; a later sound is laid at its moment."
            ),
        },
        "follow": {
            "type": "object",
            "description": "How the delay of the echo is followed as it changes, when the adapter estimates it.",
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
