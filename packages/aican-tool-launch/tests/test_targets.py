import pytest
from aican_tool_launch.targets import Refused, given_targets, target_refusal


def test_the_targets_given_are_taken_in_their_order() -> None:
    assert given_targets({"targets": ["/home/me/a.ogg", "https://example.org/b.ogg"]}) == (
        "/home/me/a.ogg",
        "https://example.org/b.ogg",
    )


def test_no_target_given_is_none() -> None:
    assert given_targets({}) == ()


def test_targets_that_are_not_a_list_are_refused() -> None:
    assert given_targets({"targets": "/a.ogg"}) == Refused(reason="targets is a list of paths or addresses")


def test_anything_but_targets_is_refused() -> None:
    assert given_targets({"targets": [], "options": ["--sout"], "mode": 1}) == Refused(
        reason="not taken: mode, options"
    )


def test_every_target_refused_is_said() -> None:
    assert given_targets({"targets": ["--sout=file", "song.ogg", "/ok.ogg"]}) == Refused(
        reason=(
            "'--sout=file' is neither an absolute path nor an absolute URI with its scheme; "
            "'song.ogg' is neither an absolute path nor an absolute URI with its scheme"
        )
    )


@pytest.mark.parametrize("target", ["/home/me/song.ogg", "file:///home/me/song.ogg", "https://example.org/s.ogg"])
def test_an_absolute_path_or_uri_is_a_target(target: str) -> None:
    assert target_refusal(target) is None


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("-v", "'-v' is neither an absolute path nor an absolute URI with its scheme"),
        ("--", "'--' is neither an absolute path nor an absolute URI with its scheme"),
        ("song.ogg", "'song.ogg' is neither an absolute path nor an absolute URI with its scheme"),
        ("file:", "'file:' is neither an absolute path nor an absolute URI with its scheme"),
        ("1http://x", "'1http://x' is neither an absolute path nor an absolute URI with its scheme"),
        ("", "'' is neither an absolute path nor an absolute URI with its scheme"),
        ("/a\0b", "'/a\\x00b' holds a NUL character"),
        (3, "3 is not a path or an address"),
    ],
)
def test_anything_else_is_refused_as_a_target(target: object, reason: str) -> None:
    assert target_refusal(target) == reason
