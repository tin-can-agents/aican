from collections.abc import Mapping
from typing import cast

from aican_telemetry_sink.settings import DEFAULT_ADAPTER, SCHEMA


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_key_shared_by_the_telemetries_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_adapter_has_its_default() -> None:
    assert properties()["adapter"]["default"] == DEFAULT_ADAPTER
