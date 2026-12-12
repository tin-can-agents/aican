from typing import cast

import pytest
from aican_transport_pipewire.settings import PipeWireSettings
from pydantic import ValidationError


def test_every_setting_is_described() -> None:
    properties = cast("dict[str, dict[str, str]]", PipeWireSettings.model_json_schema()["properties"])
    assert all(each["description"] for each in properties.values())


def test_no_setting_is_required() -> None:
    assert PipeWireSettings.model_validate({}).capture is None


def test_the_people_listened_to_are_read_from_the_table() -> None:
    assert PipeWireSettings.model_validate({"listened": ["microphone"]}).listened == frozenset({"microphone"})


def test_the_delay_of_the_echo_is_read_from_the_table() -> None:
    assert PipeWireSettings.model_validate({"reference_delay": 0.2}).reference_delay == 0.2


def test_a_negative_delay_of_the_echo_is_refused() -> None:
    with pytest.raises(ValidationError):
        _ = PipeWireSettings.model_validate({"reference_delay": -0.1})
