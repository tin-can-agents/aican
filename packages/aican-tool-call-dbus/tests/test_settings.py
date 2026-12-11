from aican_tool_call_dbus.settings import SCHEMA, unknown


def test_it_has_no_setting_to_describe() -> None:
    assert SCHEMA["properties"] == {}


def test_what_the_bridge_hands_over_is_not_unknown() -> None:
    assert unknown({"timeout": 1.0}) == []


def test_the_keys_it_does_not_know_are_told_in_order() -> None:
    assert unknown({"volume": 1, "address": "", "timeout": 1.0}) == ["address", "volume"]
