from pathlib import Path

import pytest

from aican.configuration.settings import default_config_file
from aican.entrypoints.arguments import (
    assistant_launch_options,
    authorize_options,
    config_file,
    sheets_options,
)


def test_the_config_file_is_in_the_user_configuration_directory_by_default() -> None:
    assert config_file("Bridge.", []) == default_config_file()


def test_the_config_file_can_be_given_on_the_command_line() -> None:
    assert config_file("Bridge.", ["--config", "/etc/aican.toml"]) == Path("/etc/aican.toml")


def test_the_assistant_launch_names_the_project_it_runs_from() -> None:
    assert vars(assistant_launch_options(["--project", "/src/aican"])) == {
        "config": default_config_file(),
        "project": Path("/src/aican"),
    }


def test_the_assistant_launch_needs_the_project() -> None:
    with pytest.raises(SystemExit):
        _ = assistant_launch_options([])


def test_every_declared_tool_is_settled_by_default() -> None:
    assert vars(authorize_options([])) == {"config": default_config_file(), "aliases": []}


def test_some_tools_may_be_asked_about_again() -> None:
    options = authorize_options(["--config", "/etc/vb.toml", "--alias", "VLC", "--alias", "chrono"])
    assert vars(options) == {"config": Path("/etc/vb.toml"), "aliases": ["VLC", "chrono"]}


def test_the_sheets_of_every_declared_tool_are_drawn_up_by_default() -> None:
    assert vars(sheets_options([])) == {"config": default_config_file(), "aliases": []}


def test_the_sheets_may_be_drawn_up_for_some_tools_only() -> None:
    options = sheets_options(["--config", "/etc/vb.toml", "--alias", "VLC", "--alias", "chrono"])
    assert vars(options) == {"config": Path("/etc/vb.toml"), "aliases": ["VLC", "chrono"]}
