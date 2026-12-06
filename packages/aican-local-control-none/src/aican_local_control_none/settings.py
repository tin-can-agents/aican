from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "none",
    "description": "The settings of the local control no program reaches: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}
