from typing import Final

import pytest

from aican.features.control.domain.action import DesktopLaunch, ProgramLaunch, Targets, document_of
from aican.features.control.domain.calls import (
    Launch,
    Refused,
    Start,
    environment_for,
    launch_call,
    launches,
    target_refusal,
)

ENTRY: Final = "/usr/share/applications/vlc.desktop"
PLAYER_LAUNCH: Final = ProgramLaunch(argv=("cvlc", "--control", "dbus"))


def launch(targets: Targets | None) -> DesktopLaunch:
    return DesktopLaunch(entry=ENTRY, targets=targets)


CALL: Final[dict[str, object]] = {"kind": "dbus-method", "member": "Play"}


@pytest.mark.parametrize("action", [DesktopLaunch(entry=ENTRY, targets=None), PLAYER_LAUNCH])
def test_a_desktop_entry_and_a_declared_program_launch(action: DesktopLaunch | ProgramLaunch) -> None:
    assert launches(document_of(action))


@pytest.mark.parametrize("action", [CALL, {}, {"kind": "argv", "argv": ["gh", "pr"]}])
def test_anything_else_launches_nothing(action: dict[str, object]) -> None:
    assert not launches(action)


def test_what_launches_nothing_is_no_launch() -> None:
    assert launch_call(CALL, {}) is None


def test_an_application_is_launched_with_its_targets() -> None:
    action = launch("uris")
    assert launch_call(document_of(action), {"targets": ["/home/me/a.ogg", "https://example.org/b.ogg"]}) == Launch(
        action=action, targets=("/home/me/a.ogg", "https://example.org/b.ogg")
    )


def test_an_application_is_launched_with_nothing_when_no_target_is_given() -> None:
    action = launch("uris")
    assert launch_call(document_of(action), {}) == Launch(action=action, targets=())


def test_an_application_taking_nothing_is_refused_a_target() -> None:
    assert launch_call(document_of(launch(None)), {"targets": ["/home/me/a.ogg"]}) == Refused(
        reason="this application is launched without files or addresses"
    )


@pytest.mark.parametrize("targets", ["file", "uri"])
def test_an_application_taking_one_target_is_refused_two(targets: Targets) -> None:
    assert launch_call(document_of(launch(targets)), {"targets": ["/a.ogg", "/b.ogg"]}) == Refused(
        reason="this application takes one file or address at most"
    )


def test_an_application_taking_one_target_takes_one() -> None:
    action = launch("file")
    assert launch_call(document_of(action), {"targets": ["/a.ogg"]}) == Launch(action=action, targets=("/a.ogg",))


def test_targets_that_are_not_a_list_are_refused() -> None:
    assert launch_call(document_of(launch("uris")), {"targets": "/a.ogg"}) == Refused(
        reason="targets is a list of paths or addresses"
    )


def test_a_launch_given_something_else_is_refused() -> None:
    assert launch_call(document_of(launch("uris")), {"options": ["--sout"]}) == Refused(reason="not taken: options")


def test_every_target_refused_is_said() -> None:
    assert launch_call(document_of(launch("uris")), {"targets": ["--sout=file", "song.ogg", "/ok.ogg"]}) == Refused(
        reason=(
            "'--sout=file' is neither an absolute path nor an absolute URI with its scheme; "
            "'song.ogg' is neither an absolute path nor an absolute URI with its scheme"
        )
    )


def test_a_declared_launch_starts_its_program_with_its_targets() -> None:
    assert launch_call(
        document_of(PLAYER_LAUNCH), {"targets": ["/home/me/a.ogg", "https://example.org/b.ogg"]}
    ) == Start(action=PLAYER_LAUNCH, targets=("/home/me/a.ogg", "https://example.org/b.ogg"))


def test_a_declared_launch_starts_its_program_alone_when_no_target_is_given() -> None:
    assert launch_call(document_of(PLAYER_LAUNCH), {}) == Start(action=PLAYER_LAUNCH, targets=())


def test_a_declared_launch_refuses_what_is_not_a_target() -> None:
    assert launch_call(document_of(PLAYER_LAUNCH), {"targets": ["--sout=file", "/ok.ogg"]}) == Refused(
        reason="'--sout=file' is neither an absolute path nor an absolute URI with its scheme"
    )


def test_a_declared_launch_refuses_targets_that_are_not_a_list() -> None:
    assert launch_call(document_of(PLAYER_LAUNCH), {"targets": "/a.ogg"}) == Refused(
        reason="targets is a list of paths or addresses"
    )


def test_a_declared_launch_given_something_else_is_refused() -> None:
    assert launch_call(document_of(PLAYER_LAUNCH), {"options": ["--sout"]}) == Refused(reason="not taken: options")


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


def test_a_launch_is_told_the_output_its_sound_goes_to() -> None:
    assert environment_for("aican") == {"PULSE_SINK": "aican"}


def test_a_launch_is_told_no_output_when_the_bridge_takes_no_sound() -> None:
    assert environment_for(None) == {}
