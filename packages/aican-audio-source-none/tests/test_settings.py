from aican_audio_source_none.settings import SCHEMA, unknown


def test_every_key_is_unknown_in_order() -> None:
    assert unknown({"volume": 1, "path": "x"}) == ["path", "volume"]


def test_the_schema_has_no_setting() -> None:
    assert (SCHEMA["properties"], SCHEMA["additionalProperties"]) == ({}, False)
