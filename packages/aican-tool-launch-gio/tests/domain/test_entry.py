from typing import Final

import pytest
from aican_tool_launch.targets import Refused
from aican_tool_launch_gio.domain.entry import DesktopEntry, NotAnEntry, entry_of, gio_argv, targets_of

PATH: Final = "/usr/share/applications/vlc.desktop"


def action(targets: object) -> dict[str, object]:
    return {"kind": "desktop-launch", "entry": PATH, "targets": targets}


@pytest.mark.parametrize(("targets", "limit"), [(None, 0), ("file", 1), ("uri", 1), ("files", None), ("uris", None)])
def test_a_desktop_entry_says_how_many_targets_it_takes(targets: str | None, limit: int | None) -> None:
    assert entry_of(action(targets)) == DesktopEntry(path=PATH, limit=limit)


@pytest.mark.parametrize(
    "other",
    [
        {},
        {"kind": "program-launch", "entry": PATH, "targets": None},
        {"kind": "desktop-launch", "targets": "uris"},
        action("devices"),
        action(["uris"]),
    ],
)
def test_anything_else_is_no_entry(other: dict[str, object]) -> None:
    assert entry_of(other) == NotAnEntry()


def taken(limit: int | None, *targets: str) -> tuple[str, ...] | Refused:
    return targets_of(DesktopEntry(path=PATH, limit=limit), {"targets": list(targets)})


@pytest.mark.parametrize("limit", [0, 1, None])
def test_an_application_is_launched_with_nothing_when_no_target_is_given(limit: int | None) -> None:
    assert taken(limit) == ()


def test_an_application_taking_one_target_takes_one() -> None:
    assert taken(1, "/a.ogg") == ("/a.ogg",)


def test_an_application_taking_targets_takes_them_all() -> None:
    assert taken(None, "/a.ogg", "/b.ogg") == ("/a.ogg", "/b.ogg")


def test_an_application_taking_nothing_is_refused_a_target() -> None:
    assert taken(0, "/a.ogg") == Refused(reason="this application is launched without files or addresses")


def test_an_application_taking_one_target_is_refused_two() -> None:
    assert taken(1, "/a.ogg", "/b.ogg") == Refused(reason="this application takes one file or address at most")


def test_what_is_no_target_is_refused_first() -> None:
    assert taken(1, "--sout", "/b.ogg") == Refused(
        reason="'--sout' is neither an absolute path nor an absolute URI with its scheme"
    )


def test_gio_launches_the_entry_with_its_targets_and_nothing_else() -> None:
    assert gio_argv("gio", PATH, ("/home/me/song.ogg",)) == ("gio", "launch", PATH, "/home/me/song.ogg")
