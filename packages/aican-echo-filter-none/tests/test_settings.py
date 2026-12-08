from aican_echo_filter_none.settings import SCHEMA, unknown


def test_the_keys_the_bridge_hands_over_are_not_unknown() -> None:
    assert unknown({"window": 20.0, "fewest_words": 4, "likeness": 0.75}) == []


def test_every_other_key_is_unknown_in_order() -> None:
    assert unknown({"strict": True, "likeness": 0.75, "colour": "red"}) == ["colour", "strict"]


def test_the_schema_has_no_setting() -> None:
    assert (SCHEMA["properties"], SCHEMA["additionalProperties"]) == ({}, False)
