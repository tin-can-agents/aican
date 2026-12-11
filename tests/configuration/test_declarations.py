from typing import Final

from aican.configuration.declarations import UNREAD, declared_keys, described_by, keys_of, problems_of_keys

ADAPTERS: Final = described_by(("dbus", "no-such-source"))
VLC: Final[dict[str, object]] = {"dbus": "org.mpris.MediaPlayer2.vlc", "mcp": {"command": "vlc"}}


def test_the_sources_listed_come_first_then_every_other_installed() -> None:
    assert list(ADAPTERS) == ["dbus", "argcomplete", "cobra", "mcp", "openapi"]


def test_each_source_says_the_keys_it_reads() -> None:
    assert {name: sorted(keys_of(adapter)) for name, adapter in ADAPTERS.items()} == {
        "dbus": ["dbus", "dbus_description", "dbus_path", "desktop", "launch"],
        "argcomplete": [],
        "cobra": [],
        "mcp": ["mcp"],
        "openapi": ["openapi"],
    }


def test_every_key_a_source_reads_is_kept_as_it_reads_it() -> None:
    assert declared_keys(VLC, ADAPTERS) == {
        "dbus": "org.mpris.MediaPlayer2.vlc",
        "mcp": {"command": "vlc", "args": []},
    }


def test_what_a_source_refuses_is_not_kept() -> None:
    assert declared_keys({**VLC, "dbus": "vlc"}, ADAPTERS) == {"mcp": {"command": "vlc", "args": []}}


def test_a_tool_well_declared_has_no_problem() -> None:
    assert problems_of_keys(VLC, ADAPTERS) == ()


def test_a_key_no_source_reads_is_a_problem() -> None:
    problems = problems_of_keys({**VLC, "soap": 1, "grpc": 2}, ADAPTERS)
    assert [(each.detail, each.message) for each in problems] == [("grpc", UNREAD), ("soap", UNREAD)]


def test_what_a_source_refuses_is_a_problem() -> None:
    assert [each.detail for each in problems_of_keys({**VLC, "dbus": "vlc"}, ADAPTERS)] == ["dbus"]
