import json
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Mapping

type Fields = Mapping[str, object]


def _fields(value: object) -> Fields | None:
    return cast("Fields", value) if isinstance(value, dict) else None


def object_of(text: str | bytes) -> Fields:
    return _fields(cast("object", json.loads(text))) or {}


def text_in(fields: Fields, key: str) -> str:
    return optional_text_in(fields, key) or ""


def optional_text_in(fields: Fields, key: str) -> str | None:
    value = fields.get(key)
    return value if isinstance(value, str) else None


def flag_in(fields: Fields, key: str) -> bool:
    return fields.get(key) is True


def objects_in(fields: Fields, key: str) -> tuple[Fields, ...] | None:
    value = fields.get(key)
    if not isinstance(value, list):
        return None
    return tuple(found for item in cast("list[object]", value) if (found := _fields(item)) is not None)


def object_in(fields: Fields, key: str) -> Fields:
    return _fields(fields.get(key)) or {}
