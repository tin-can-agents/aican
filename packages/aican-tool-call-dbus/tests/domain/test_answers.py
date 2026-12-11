from aican_tool_call_dbus.domain.answers import json_value


def test_bytes_and_structures_come_back_as_lists() -> None:
    assert json_value((b"ab", ("x", 1))) == [[97, 98], ["x", 1]]


def test_keys_come_back_as_text() -> None:
    assert json_value({1: "one"}) == {"1": "one"}


def test_what_a_dictionary_holds_is_converted_too() -> None:
    assert json_value({"covers": [b"a"]}) == {"covers": [[97]]}
