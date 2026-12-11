from aican_local_control_dbus.settings import SCHEMA, unknown


def test_it_has_no_setting_to_describe() -> None:
    assert SCHEMA["properties"] == {}


def test_every_key_is_unknown_and_told_in_order() -> None:
    assert unknown({"volume": 1, "address": ""}) == ["address", "volume"]
