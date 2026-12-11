from aican_turn_detector_silence.settings import SCHEMA, unknown


def test_every_key_is_unknown_in_order() -> None:
    assert unknown({"turn_threshold": 0.5, "short_pause": 0.2}) == ["short_pause", "turn_threshold"]


def test_the_schema_has_no_setting() -> None:
    assert (SCHEMA["properties"], SCHEMA["additionalProperties"]) == ({}, False)
