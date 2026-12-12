import re
from importlib import import_module
from importlib.util import find_spec
from typing import Final, cast

import pytest
from aican_kernel.discovery import installed_entry_points

from aican.configuration.settings import Settings
from tests.architecture.test_workspace import contract_members

CONTRACTS: Final = tuple(member.module for member in contract_members())
NAME_AS_CODE: Final = re.compile(r"`([a-z_]+)`|\[(?:[a-z_]+\.)+([a-z_]+)\]")


def _adapter_names() -> frozenset[str]:
    groups = {cast("str", import_module(f"{contract}.discovery").GROUP) for contract in CONTRACTS}
    return frozenset(entry.name for group in sorted(groups) for entry in installed_entry_points().select(group=group))


ADAPTERS: Final = _adapter_names()


def _descriptions(node: object) -> tuple[str, ...]:
    if isinstance(node, dict):
        items = cast("dict[str, object]", node).items()
        return tuple(
            text
            for key, value in items
            for text in ((value,) if key == "description" and isinstance(value, str) else _descriptions(value))
        )
    if isinstance(node, list):
        return tuple(text for value in cast("list[object]", node) for text in _descriptions(value))
    return ()


def named_adapters(schema: object) -> list[str]:
    return sorted(
        {
            name
            for text in _descriptions(schema)
            for pair in cast("list[tuple[str, str]]", NAME_AS_CODE.findall(text))
            for name in pair
            if name in ADAPTERS
        }
    )


def _schema_of(contract: str) -> object:
    return cast("object", getattr(import_module(f"{contract}.settings"), "SCHEMA", {}))


def _with_settings() -> tuple[str, ...]:
    return tuple(contract for contract in CONTRACTS if find_spec(f"{contract}.settings") is not None)


def test_no_description_of_the_core_settings_names_an_adapter() -> None:
    assert named_adapters(Settings.model_json_schema()) == []


@pytest.mark.parametrize("contract", _with_settings())
def test_no_description_of_a_contract_names_an_adapter(contract: str) -> None:
    assert named_adapters(_schema_of(contract)) == []


def test_the_rule_sees_an_adapter_named_as_code_or_as_its_table() -> None:
    assert named_adapters(
        {"properties": {"adapter": {"description": "`mumble`, or [transport.livekit]"}}, "items": [{"description": ""}]}
    ) == ["livekit", "mumble"]


def test_the_rule_finds_the_installed_adapters() -> None:
    assert {"mumble", "router"} <= ADAPTERS
