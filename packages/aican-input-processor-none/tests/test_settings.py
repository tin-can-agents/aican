from aican_input_processor_none.settings import SCHEMA, unknown


def test_every_key_is_unknown_in_order() -> None:
    assert unknown({"volume": 1, "directory": "x"}) == ["directory", "volume"]


def test_the_schema_has_no_setting() -> None:
    assert (SCHEMA["properties"], SCHEMA["additionalProperties"]) == ({}, False)
