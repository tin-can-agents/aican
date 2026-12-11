import pytest
from aican_tool_launch_setsid.domain.program import program_of, setsid_argv


def test_a_declared_program_is_launched_with_its_arguments() -> None:
    assert program_of({"kind": "program-launch", "argv": ["cvlc", "--control", "dbus"]}) == (
        "cvlc",
        "--control",
        "dbus",
    )


@pytest.mark.parametrize(
    "other",
    [
        {},
        {"kind": "desktop-launch", "argv": ["cvlc"]},
        {"kind": "program-launch"},
        {"kind": "program-launch", "argv": "cvlc"},
        {"kind": "program-launch", "argv": ["cvlc", None]},
        {"kind": "program-launch", "argv": []},
    ],
)
def test_anything_else_launches_no_program(other: dict[str, object]) -> None:
    assert program_of(other) == ()


def test_setsid_forks_the_declared_program_with_the_targets_after_its_arguments() -> None:
    assert setsid_argv("setsid", ("cvlc", "--control", "dbus"), ("/home/me/song.ogg",)) == (
        "setsid",
        "--fork",
        "cvlc",
        "--control",
        "dbus",
        "/home/me/song.ogg",
    )
