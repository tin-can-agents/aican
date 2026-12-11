from dataclasses import replace
from typing import Final

from aican_tool_description_dbus.domain.application import Application, presented

NAME: Final = "org.mpris.MediaPlayer2.vlc"
LIVE: Final = Application(alias="vlc", name=NAME, path=None, descriptions=(), desktop=None, launch=())
DESCRIBED: Final = replace(
    LIVE, path="/org/mpris/MediaPlayer2", descriptions=("https://example.org/root.xml", "/home/me/player.xml")
)


def test_an_application_is_presented_by_its_name_on_the_bus() -> None:
    assert presented(LIVE, "").ways == ("the D-Bus name org.mpris.MediaPlayer2.vlc",)


def test_a_described_application_names_its_descriptions_and_its_desktop_entry() -> None:
    assert presented(replace(DESCRIBED, desktop="vlc"), "").ways == (
        "the D-Bus name org.mpris.MediaPlayer2.vlc",
        "described by https://example.org/root.xml and /home/me/player.xml",
        "launched from the desktop entry vlc",
    )


def test_an_application_names_the_command_that_launches_it() -> None:
    assert presented(replace(LIVE, launch=("cvlc", "-v")), "cvlc -v").ways == (
        "the D-Bus name org.mpris.MediaPlayer2.vlc",
        "launched by the command cvlc -v followed by the paths or addresses it is given",
    )


def test_the_sheet_of_an_application_comes_from_its_introspection() -> None:
    assert presented(LIVE, "").drawing == "from its D-Bus introspection, without starting it"


def test_the_sheet_of_a_described_application_comes_from_its_descriptions() -> None:
    assert presented(DESCRIBED, "").drawing == ("from these descriptions, without starting it nor asking it anything")


def test_the_sheet_of_a_described_application_comes_from_its_desktop_entry_too() -> None:
    assert presented(replace(DESCRIBED, desktop="vlc"), "").drawing == (
        "from these descriptions and this entry, without starting it nor asking it anything"
    )
