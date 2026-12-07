from typing import cast

from aican_transport_pipewire.settings import PipeWireSettings


def test_every_setting_is_described() -> None:
    properties = cast("dict[str, dict[str, str]]", PipeWireSettings.model_json_schema()["properties"])
    assert all(each["description"] for each in properties.values())


def test_no_setting_is_required() -> None:
    assert PipeWireSettings.model_validate({}).capture is None
