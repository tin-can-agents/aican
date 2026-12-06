from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "none",
    "description": "The settings of the input processor that leaves what is heard as it is: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
