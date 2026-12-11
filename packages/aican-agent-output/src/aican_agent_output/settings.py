from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTERS: Final = ()
DEFAULT_RETENTION: Final = 7

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "agent_output",
    "description": (
        "Where what the agent says and does is sent, beside the history kept on this machine. The keys below are "
        "shared by every output; the settings of one output live in the table named after it, such as "
        "[agent_output.file], which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapters": {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "uniqueItems": True,
            "default": list(DEFAULT_ADAPTERS),
            "description": (
                "Names of the outputs, as their packages register them in the entry point group "
                "aican.agent_outputs: `file` appends to a file, `socket` streams to the programs that connect to a "
                "Unix socket; none by default. One that fails is told in the log and leaves the voice and the others "
                "as they are. A change needs a restart."
            ),
        },
        "retention": {
            "type": "integer",
            "exclusiveMinimum": 0,
            "default": DEFAULT_RETENTION,
            "description": (
                "How many days the history keeps each message, in `~/.local/state/aican/history`: what is older is "
                "deleted when the bridge starts and every hour while it runs, and `aican history clear` deletes "
                "everything at once. A change needs a restart."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one output, named after it, which only that adapter reads.",
    },
}
