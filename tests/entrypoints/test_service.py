import sysconfig
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never

import click
import pytest
from aican_kernel.launches import Launch, no_variables
from click.testing import CliRunner

from aican.entrypoints.command_line import aican
from aican.entrypoints.service import launched, launches_of, run_bridge

if TYPE_CHECKING:
    from aican_kernel.launches import Environment

SETTINGS: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "{transport}"
"""
COMMAND: Final = ("bridge", "--config", "config.toml")
REFUSED: Final = '[transport]\nadapter = ""\n'


class ReplacedError(Exception):
    def __init__(self, program: str, arguments: tuple[str, ...], environment: Environment) -> None:
        super().__init__(program)
        self.program: str = program
        self.arguments: tuple[str, ...] = arguments
        self.environment: Environment = environment


def replaced(program: str, arguments: tuple[str, ...], environment: Environment, /) -> Never:
    raise ReplacedError(program, arguments, environment)


def missing(program: str, _arguments: tuple[str, ...], _environment: Environment, /) -> Never:
    raise FileNotFoundError(2, "No such file or directory", program)


def config_with(home: Path, text: str) -> Path:
    config = home / "config.toml"
    _ = config.write_text(text, encoding="utf-8")
    return config


def run_with(home: Path, transport: str) -> ReplacedError:
    with pytest.raises(ReplacedError) as ran:
        run_bridge(config_with(home, SETTINGS.format(transport=transport)), {"HOME": "/home/someone"}, replaced)
    return ran.value


def bridge() -> str:
    return str(Path(sysconfig.get_path("scripts")) / "aican-channel")


def test_the_bridge_runs_on_the_settings_given(tmp_path: Path) -> None:
    assert run_with(tmp_path, "mumble").arguments == (bridge(), "--config", str(tmp_path / "config.toml"))


def test_the_bridge_runs_through_the_program_its_transport_declares(tmp_path: Path) -> None:
    ran = run_with(tmp_path, "pipewire")
    assert (ran.program, ran.arguments[:2]) == ("pw-jack", ("pw-jack", bridge()))


def test_the_bridge_keeps_the_environment(tmp_path: Path) -> None:
    assert run_with(tmp_path, "mumble").environment["HOME"] == "/home/someone"


def test_a_program_that_cannot_be_run_is_named(tmp_path: Path) -> None:
    with pytest.raises(click.ClickException, match="pw-jack, which launches the bridge"):
        run_bridge(config_with(tmp_path, SETTINGS.format(transport="pipewire")), {}, missing)


def test_the_bridge_does_not_run_on_refused_settings(tmp_path: Path) -> None:
    config = str(config_with(tmp_path, REFUSED))
    result = CliRunner().invoke(aican, ["--config", config, "service", "run"])
    assert (result.exit_code, "nothing started" in result.stderr) == (1, True)


def searching(folder: str) -> Launch:
    def variables(environment: Environment, /) -> Environment:
        return {"SEARCHED": f"{folder}:{environment.get('SEARCHED', '')}"}

    return Launch(prefix=(), variables=variables)


def wrapped_in(*prefix: str) -> Launch:
    return Launch(prefix=prefix, variables=no_variables)


def test_without_a_declaration_the_command_runs_as_it_is() -> None:
    assert launched(COMMAND, (), {}).arguments == COMMAND


def test_the_command_follows_the_prefixes_declared() -> None:
    launch = launched(COMMAND, (wrapped_in("outer", "--quiet"), wrapped_in("inner")), {})
    assert launch.arguments == ("outer", "--quiet", "inner", *COMMAND)


def test_the_environment_is_kept() -> None:
    assert launched(COMMAND, (), {"HOME": "/home/someone"}).environment == {"HOME": "/home/someone"}


def test_each_declaration_completes_the_variables_of_the_one_before() -> None:
    launch = launched(COMMAND, (searching("/first"), searching("/second")), {"SEARCHED": "/system"})
    assert launch.environment == {"SEARCHED": "/second:/first:/system"}


def test_the_declarations_applied_are_those_of_the_adapters_chosen() -> None:
    assert [launch.prefix for launch in launches_of({"transport.pipewire"})] == [("pw-jack",)]


def test_an_adapter_that_declares_nothing_changes_nothing() -> None:
    assert launches_of({"transport.mumble"}) == ()
