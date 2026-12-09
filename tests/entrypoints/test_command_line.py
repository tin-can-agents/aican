from pathlib import Path
from typing import Final

import click
from click.testing import CliRunner

from aican.entrypoints.command_line import aican

TRANSPORT: Final = """
[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""


def helped(*path: str) -> str:
    return CliRunner().invoke(aican, [*path, "--help"]).output


def commands(group: click.Command, path: tuple[str, ...]) -> list[tuple[tuple[str, ...], click.Command]]:
    found = [(path, group)]
    if isinstance(group, click.Group):
        found.extend(
            pair for name, command in sorted(group.commands.items()) for pair in commands(command, (*path, name))
        )
    return found


def config_without_tools(home: Path) -> str:
    config = home / "config.toml"
    _ = config.write_text(TRANSPORT, encoding="utf-8")
    return str(config)


def undocumented_commands() -> list[tuple[str, ...]]:
    return [path for path, command in commands(aican, ("aican",)) if not command.help]


def undocumented_options() -> list[tuple[tuple[str, ...], str | None]]:
    return [
        (path, parameter.name)
        for path, command in commands(aican, ("aican",))
        for parameter in command.params
        if isinstance(parameter, click.Option) and not parameter.help
    ]


def test_the_command_lists_its_nouns() -> None:
    assert ("tools" in helped(), "settings" in helped()) == (True, True)


def test_the_tools_are_refreshed_under_their_noun() -> None:
    assert "refresh" in helped("tools")


def test_the_settings_are_reloaded_under_their_noun() -> None:
    assert "reload" in helped("settings")


def test_every_command_says_what_it_does() -> None:
    assert undocumented_commands() == []


def test_every_option_says_what_it_does() -> None:
    assert undocumented_options() == []


def test_the_tools_are_refreshed_through_aican(tmp_path: Path) -> None:
    result = CliRunner().invoke(aican, ["tools", "refresh", "--config", config_without_tools(tmp_path)])
    assert (result.exit_code, result.output) == (0, "")


def test_the_settings_are_reloaded_through_aican(tmp_path: Path) -> None:
    result = CliRunner().invoke(aican, ["settings", "reload"], env={"XDG_RUNTIME_DIR": str(tmp_path)})
    assert (result.exit_code, "no bridge runs" in result.output) == (1, True)
