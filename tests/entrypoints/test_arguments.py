from pathlib import Path

import pytest

from aican.configuration.settings import default_config_file
from aican.entrypoints.arguments import (
    assistant_launch_options,
    config_file,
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
