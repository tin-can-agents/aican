import io
from pathlib import Path
from typing import Final

import click
from aican_kernel.commands import Command
from aican_kernel.discovery import registered_commands
from click.testing import CliRunner

from aican.entrypoints.command_line import aican
from aican.entrypoints.commands.adapter_commands import spelled
from aican.libraries.console.invocation import Terminal

TRANSPORT: Final = """
[assistant.acp]
command = "agent"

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


def undocumented_arguments() -> list[tuple[str, ...]]:
    return [
        path
        for path, command in commands(aican, ("aican",))
        if any(isinstance(parameter, click.Argument) for parameter in command.params) and not command.epilog
    ]


def test_the_command_lists_its_nouns() -> None:
    assert ("tools" in helped(), "settings" in helped()) == (True, True)


def test_the_tools_are_allowed_denied_listed_and_refreshed_under_their_noun() -> None:
    assert {("tools", "allow"), ("tools", "deny"), ("tools", "list"), ("tools", "refresh")} <= dict(
        commands(aican, ())
    ).keys()


def adapter_paths() -> set[tuple[str, ...]]:
    return {
        tuple(spelled(part) for part in name.split(".", maxsplit=2))
        for name, command in registered_commands()
        if isinstance(command, Command)
    }


def test_the_transport_is_chosen_and_listed_under_its_noun() -> None:
    assert {("transport", "use"), ("transport", "list")} <= dict(commands(aican, ())).keys()


def test_every_command_of_an_adapter_is_reached_under_its_port_and_its_adapter_beside_the_verbs_of_the_core() -> None:
    assert adapter_paths() <= dict(commands(aican, ())).keys()


def test_the_settings_are_reloaded_under_their_noun() -> None:
    assert "reload" in helped("settings")


def test_the_settings_file_is_an_option_of_the_command_itself() -> None:
    assert "--config" in helped()


def test_every_command_says_what_it_does() -> None:
    assert undocumented_commands() == []


def test_every_option_says_what_it_does() -> None:
    assert undocumented_options() == []


def test_every_command_that_takes_arguments_describes_them() -> None:
    assert undocumented_arguments() == []


def test_the_tools_are_listed_through_the_streams_of_the_process(tmp_path: Path) -> None:
    result = CliRunner().invoke(aican, ["--config", config_without_tools(tmp_path), "tools", "list"])
    assert (result.exit_code, result.output) == (0, "")


def test_the_tools_are_listed_through_the_terminal_given(tmp_path: Path) -> None:
    terminal = Terminal(incoming=io.StringIO(), outgoing=io.StringIO())
    result = CliRunner().invoke(aican, ["--config", config_without_tools(tmp_path), "tools", "list"], obj=terminal)
    assert (result.exit_code, result.output) == (0, "")


def test_a_failure_exits_with_one_and_its_message_on_the_error_output(tmp_path: Path) -> None:
    result = CliRunner().invoke(aican, ["settings", "reload"], env={"XDG_RUNTIME_DIR": str(tmp_path)})
    assert (result.exit_code, "no bridge runs" in result.stderr) == (1, True)


def test_a_wrong_usage_exits_with_two(tmp_path: Path) -> None:
    result = CliRunner().invoke(aican, ["--config", config_without_tools(tmp_path), "tools", "refresh", "ghost"])
    assert (result.exit_code, "not declared" in result.stderr) == (2, True)


def test_a_session_cannot_start_without_a_running_bridge(tmp_path: Path) -> None:
    started = CliRunner().invoke(aican, ["session", "start"], env={"XDG_RUNTIME_DIR": str(tmp_path)})
    assert (started.exit_code, "no bridge runs" in started.output) == (1, True)
