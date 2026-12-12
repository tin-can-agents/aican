from collections.abc import Mapping
from dataclasses import fields
from typing import cast

from aican_transport.capabilities import Capabilities
from aican_transport.settings import SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def undescribed() -> list[str]:
    return [name for name, field in properties().items() if not field.get("description")]


def distrustable() -> list[object]:
    items = cast("Mapping[str, list[object]]", properties()["distrusted"]["items"])
    return items["enum"]


def test_every_key_shared_by_the_transports_has_a_description() -> None:
    assert undescribed() == []


def test_the_keys_shared_by_the_transports_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == ["adapter", "allowed", "distrusted", "listened"]


def test_the_adapter_is_the_one_key_every_transport_section_needs() -> None:
    assert SCHEMA["required"] == ["adapter"]


def test_every_capability_and_only_a_capability_can_be_distrusted() -> None:
    assert distrustable() == [field.name for field in fields(Capabilities)]


def test_each_adapter_keeps_its_own_settings_in_a_table_named_after_it() -> None:
    assert SCHEMA["additionalProperties"] == {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    }
