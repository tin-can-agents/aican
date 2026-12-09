from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "hassil"

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "grammar",
    "description": (
        "What recognises the words of an order to your tools or to the bridge's own voice. None is built when no "
        "declared tool follows a standard and the language pack words no order to the bridge. The settings of one "
        "adapter live in the table named after it, which only that adapter reads."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the grammar adapter, as its package registers it in the entry point group "
                "aican.grammars. A change takes effect at the next reload."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
