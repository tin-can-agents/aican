from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "silence",
    "description": "The settings of the turn detector that ends a sentence by silence alone: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
