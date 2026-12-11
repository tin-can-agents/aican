from collections.abc import Mapping
from typing import cast

from aican_tool_launch.settings import DEFAULT_ADAPTERS, SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_shared_key_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_shared_keys_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == ["adapters"]


def test_the_adapters_have_their_default() -> None:
    assert (properties()["adapters"]["default"], DEFAULT_ADAPTERS) == (["gio", "setsid"], ("gio", "setsid"))
