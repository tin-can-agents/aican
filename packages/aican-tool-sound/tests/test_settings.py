from collections.abc import Mapping
from typing import cast

from aican_tool_sound.settings import DEFAULT_ADAPTER, HELD, SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_key_shared_by_the_tool_sounds_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_keys_shared_by_the_tool_sounds_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == ["adapter", "held"]


def test_the_adapter_and_the_sound_held_have_their_defaults() -> None:
    assert (properties()["adapter"]["default"], properties()["held"]["default"]) == (DEFAULT_ADAPTER, HELD)


def test_each_adapter_keeps_its_own_settings_in_a_table_named_after_it() -> None:
    assert SCHEMA["additionalProperties"] == {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    }
