import pytest
from aican_assistant_claude_code.json_object import (
    flag_in,
    object_in,
    object_of,
    objects_in,
    optional_text_in,
    text_in,
)


def test_a_json_object_is_read_as_its_fields() -> None:
    assert object_of('{"a": 1}') == {"a": 1}


def test_a_json_document_that_is_not_an_object_has_no_field() -> None:
    assert object_of("[1, 2]") == {}


def test_a_text_that_is_not_json_is_refused() -> None:
    with pytest.raises(ValueError, match="Expecting value"):
        _ = object_of("not json")


def test_a_text_field_is_read() -> None:
    assert text_in({"a": "b"}, "a") == "b"


def test_a_text_field_missing_or_of_another_type_is_empty() -> None:
    assert (text_in({}, "a"), text_in({"a": 1}, "a")) == ("", "")


def test_an_optional_text_field_missing_or_of_another_type_is_none() -> None:
    assert (optional_text_in({"a": "b"}, "a"), optional_text_in({}, "a"), optional_text_in({"a": 1}, "a")) == (
        "b",
        None,
        None,
    )


def test_a_flag_is_set_only_by_true() -> None:
    assert (flag_in({"a": True}, "a"), flag_in({"a": "yes"}, "a"), flag_in({}, "a")) == (True, False, False)


def test_a_list_of_objects_is_read_without_what_is_not_an_object() -> None:
    assert objects_in({"a": [{"b": 1}, 2, "c"]}, "a") == ({"b": 1},)


def test_a_list_of_objects_missing_or_of_another_type_is_none() -> None:
    assert (objects_in({}, "a"), objects_in({"a": "b"}, "a")) == (None, None)


def test_an_object_field_is_read() -> None:
    assert object_in({"a": {"b": "c"}}, "a") == {"b": "c"}


def test_an_object_field_missing_or_of_another_type_has_no_field() -> None:
    assert (object_in({}, "a"), object_in({"a": [1]}, "a")) == ({}, {})
