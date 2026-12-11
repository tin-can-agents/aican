from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping

SCHEMA: Final[Mapping[str, object]] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "none",
    "description": "The settings of the tool sound that brings in no sound: it has none.",
    "type": "object",
    "properties": {},
    "additionalProperties": False,
}


def unknown(section: Mapping[str, object]) -> list[str]:
    return sorted(section)
