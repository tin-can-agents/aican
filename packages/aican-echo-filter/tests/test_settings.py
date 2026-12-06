from collections.abc import Mapping
from typing import cast

from aican_echo_filter.settings import DEFAULT_ADAPTER, SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_key_shared_by_the_adapters_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_keys_shared_by_the_adapters_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == ["adapter", "fewest_words", "likeness", "window"]


def test_the_adapter_has_its_default() -> None:
    assert (properties()["adapter"]["default"], DEFAULT_ADAPTER) == ("rapidfuzz", "rapidfuzz")


def test_each_adapter_keeps_its_own_settings_in_a_table_named_after_it() -> None:
    assert SCHEMA["additionalProperties"] == {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    }
