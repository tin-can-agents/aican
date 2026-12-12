from collections.abc import Mapping
from dataclasses import fields
from typing import cast

from aican_transport.capabilities import Capabilities
from aican_transport.settings import SCHEMA, TABLE


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def shared_in_each_table() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", TABLE["properties"])


def undescribed() -> list[str]:
    return [name for name, field in properties().items() if not field.get("description")]


def undescribed_in_each_table() -> list[str]:
    return [name for name, field in shared_in_each_table().items() if not field.get("description")]


def distrustable() -> list[object]:
    items = cast("Mapping[str, list[object]]", properties()["distrusted"]["items"])
    return items["enum"]


def test_every_key_shared_by_the_transports_has_a_description() -> None:
    assert undescribed() == []


def test_the_keys_shared_by_the_transports_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == ["adapter", "allowed", "distrusted"]


def test_the_adapter_is_the_one_key_every_transport_section_needs() -> None:
    assert SCHEMA["required"] == ["adapter"]


def test_every_capability_and_only_a_capability_can_be_distrusted() -> None:
    assert distrustable() == [field.name for field in fields(Capabilities)]


def test_each_adapter_keeps_its_own_settings_in_a_table_named_after_it() -> None:
    assert SCHEMA["additionalProperties"] == TABLE


def test_the_table_of_each_adapter_holds_the_people_listened_to_and_the_delay_of_its_echo() -> None:
    assert sorted(shared_in_each_table()) == ["listened", "reference_delay"]


def test_every_key_each_table_holds_has_a_description() -> None:
    assert undescribed_in_each_table() == []
