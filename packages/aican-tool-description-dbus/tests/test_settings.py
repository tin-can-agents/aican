from typing import Final

import pytest
from aican_tool_description_dbus.domain.application import Application
from aican_tool_description_dbus.settings import DbusKeys, DbusSettings, application_of
from pydantic import ValidationError

NAME: Final = "org.mpris.MediaPlayer2.vlc"
MPRIS: Final = "https://gitlab.freedesktop.org/mpris/mpris-spec/-/raw/84d2ccffdf/spec/org.mpris.MediaPlayer2.xml"


def refused(match: str, **keys: object) -> None:
    with pytest.raises(ValidationError, match=match):
        _ = DbusKeys.model_validate(keys)


def test_an_application_has_five_seconds_to_describe_itself_by_default() -> None:
    assert (DbusSettings().timeout, DbusSettings().largest) == (5.0, 64)


def test_an_application_is_declared_with_all_it_publishes() -> None:
    keys: dict[str, object] = {
        "dbus": NAME,
        "dbus_path": "/org/mpris/MediaPlayer2",
        "dbus_description": [MPRIS, "~/mpris/player.xml"],
        "desktop": "vlc",
    }
    assert application_of("VLC", keys) == Application(
        alias="VLC",
        name=NAME,
        path="/org/mpris/MediaPlayer2",
        descriptions=(MPRIS, "~/mpris/player.xml"),
        desktop="vlc",
        launch=(),
    )


def test_an_application_may_declare_the_command_it_is_launched_with() -> None:
    application = application_of("VLC", {"dbus": NAME, "launch": ["cvlc", "--control", "dbus"]})
    assert application is not None
    assert application.launch == ("cvlc", "--control", "dbus")


def test_the_keys_of_other_sources_are_left_out() -> None:
    assert application_of("chrono", {"mcp": {"command": "chrono"}}) is None


@pytest.mark.parametrize("name", ["vlc", "", ".org.vlc", "org..vlc", "org.1vlc", "org.vlc!"])
def test_a_name_that_is_no_well_known_name_of_the_bus_is_refused(name: str) -> None:
    refused("dbus", dbus=name)


@pytest.mark.parametrize("link", ["http://example.org/spec.xml", "spec.xml", "https://", "https://a b"])
def test_a_description_that_is_neither_https_nor_a_local_path_is_refused(link: str) -> None:
    refused("dbus_description", dbus=NAME, dbus_path="/", dbus_description=[link])


@pytest.mark.parametrize("path", ["org/mpris", "/org/", "/org mpris", ""])
def test_a_path_that_is_no_object_path_is_refused(path: str) -> None:
    refused("dbus_path", dbus=NAME, dbus_path=path, dbus_description=[MPRIS])


@pytest.mark.parametrize("desktop", ["", "../vlc", "apps/vlc", ".vlc", "vlc.desktop"])
def test_a_desktop_entry_that_is_not_a_desktop_file_id_is_refused(desktop: str) -> None:
    refused("desktop", dbus=NAME, desktop=desktop)


def test_a_description_without_its_path_is_refused() -> None:
    refused("linked without its dbus_path", dbus=NAME, dbus_description=[MPRIS])


def test_a_description_without_a_name_is_refused() -> None:
    refused("linked without a dbus name", dbus_path="/", dbus_description=[MPRIS])


def test_a_path_without_a_description_is_refused() -> None:
    refused("given without a dbus_description", dbus=NAME, dbus_path="/")


def test_a_desktop_entry_without_a_name_is_refused() -> None:
    refused("a desktop entry is named without a dbus name", desktop="vlc")


def test_a_launch_command_without_a_name_is_refused() -> None:
    refused("a launch command is declared without a dbus name", launch=["cvlc"])


def test_a_launch_command_beside_a_desktop_entry_is_refused() -> None:
    refused("either by its desktop entry or by its launch command", dbus=NAME, desktop="vlc", launch=["cvlc"])


def test_a_launch_command_with_an_empty_program_is_refused() -> None:
    refused("launch", dbus=NAME, launch=["", "--control", "dbus"])
