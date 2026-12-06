from aican_testing.error_reporter_conformance import unnamed


def test_a_destination_named_by_nothing_is_wrong() -> None:
    assert unnamed("") == ["the destination is named by an empty string"]


def test_an_absent_destination_is_right() -> None:
    assert unnamed(None) == []
