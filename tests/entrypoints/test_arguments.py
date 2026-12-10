from pathlib import Path

from aican.configuration.settings import default_config_file
from aican.entrypoints.arguments import config_file


def test_the_config_file_is_in_the_user_configuration_directory_by_default() -> None:
    assert config_file("Bridge.", []) == default_config_file()


def test_the_config_file_can_be_given_on_the_command_line() -> None:
    assert config_file("Bridge.", ["--config", "/etc/aican.toml"]) == Path("/etc/aican.toml")
