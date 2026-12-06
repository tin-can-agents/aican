from collections.abc import Mapping
from typing import cast

from aican_recording.settings import (
    DEFAULT_ADAPTER,
    DEFAULT_JITTER,
    DEFAULT_LONGEST,
    DEFAULT_PATIENCE,
    DEFAULT_RETENTION,
    DEFAULT_SILENCE,
    SCHEMA,
)


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_key_shared_by_the_recordings_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_shared_keys_have_their_defaults() -> None:
    assert [field["default"] for field in properties().values()] == [
        DEFAULT_ADAPTER,
        DEFAULT_RETENTION,
        DEFAULT_SILENCE,
        DEFAULT_LONGEST,
        DEFAULT_PATIENCE,
        DEFAULT_JITTER,
    ]
