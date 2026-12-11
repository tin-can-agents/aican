from collections.abc import Mapping
from typing import cast

from aican_agent_output.settings import DEFAULT_ADAPTERS, DEFAULT_HISTORY, DEFAULT_RETENTION, SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_shared_key_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_shared_keys_have_their_defaults() -> None:
    assert {name: field["default"] for name, field in properties().items()} == {
        "adapters": list(DEFAULT_ADAPTERS),
        "history": DEFAULT_HISTORY,
        "retention": DEFAULT_RETENTION,
    }
