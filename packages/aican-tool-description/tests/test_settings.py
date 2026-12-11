from collections.abc import Mapping
from typing import cast

from aican_tool_description.settings import DEFAULT_SOURCES, SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_shared_key_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_shared_keys_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == ["sources"]


def test_the_sources_have_their_default() -> None:
    assert (properties()["sources"]["default"], DEFAULT_SOURCES) == (
        ["mcp", "openapi", "dbus", "cobra", "argcomplete"],
        ("mcp", "openapi", "dbus", "cobra", "argcomplete"),
    )
