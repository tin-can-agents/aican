import sysconfig
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never

import anyio
import click
import pytest
from aican_kernel.events import Event
from aican_kernel.launches import Launch, no_variables
from click.testing import CliRunner, Result

from aican.configuration.settings import LocalControlSettings
from aican.entrypoints.command_line import aican
from aican.entrypoints.commands.service import launched, launches_of, run_bridge, unit
from aican.entrypoints.control.orders import opened_local_control

if TYPE_CHECKING:
    from aican_kernel.launches import Environment

SETTINGS: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "{transport}"
"""
COMMAND: Final = ("bridge", "--config", "config.toml")
VALID: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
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
    return str(Path(sysconfig.get_path("scripts")) / "aican-bridge")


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


def lines_of(text: str) -> list[str]:
    return text.splitlines()


def test_the_unit_runs_the_bridge_on_the_settings_given() -> None:
    program = Path(sysconfig.get_path("scripts")) / "aican"
    written = unit(Path("/etc/my aican.toml"), Path("/work"), "/bin")
    assert f'ExecStart=:"{program}" --config "/etc/my aican.toml" service run' in lines_of(written)


def test_the_unit_runs_the_bridge_in_the_folder_the_agent_works_in() -> None:
    assert "WorkingDirectory=/work" in lines_of(unit(Path("/etc/aican.toml"), Path("/work"), "/bin"))


def test_the_unit_finds_the_programs_found_where_it_is_installed() -> None:
    assert 'Environment="PATH=/bin:/opt/node"' in lines_of(
        unit(Path("/etc/aican.toml"), Path("/work"), "/bin:/opt/node")
    )


def test_a_settings_file_named_from_the_current_folder_is_found_from_any() -> None:
    assert f'"{Path.cwd()}/aican.toml"' in unit(Path("aican.toml"), Path("/work"), "/bin")


@pytest.fixture
def programs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    found = tmp_path / "programs"
    found.mkdir()
    monkeypatch.setenv("PATH", str(found))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return found


@pytest.fixture
def machine(programs: Path) -> Path:
    for program in ("systemctl", "loginctl"):
        script = programs / program
        _ = script.write_text(f'#!/bin/sh\necho "{program} $*" >> "{programs}/../called"\n', encoding="utf-8")
        script.chmod(0o755)
    return programs.parent


def serviced(home: Path, verb: str) -> Result:
    config = str(config_with(home, SETTINGS.format(transport="mumble")))
    return CliRunner().invoke(aican, ["--config", config, "service", verb])


def test_the_installed_service_is_the_unit_the_package_ships(machine: Path) -> None:
    _ = serviced(machine, "install")
    assert (machine / "systemd" / "user" / "aican.service").read_text(encoding="utf-8") == unit(
        machine / "config.toml", Path.cwd(), str(machine / "programs")
    )


def test_the_installation_tells_how_to_start_the_service_at_once(machine: Path) -> None:
    assert "systemctl --user start aican.service" in serviced(machine, "install").output


def test_a_service_is_not_installed_on_refused_settings(machine: Path) -> None:
    config = str(config_with(machine, REFUSED))
    _ = CliRunner().invoke(aican, ["--config", config, "service", "install"])
    assert not (machine / "systemd").exists()


def test_a_service_stopped_is_stopped(machine: Path) -> None:
    _ = serviced(machine, "stop")
    assert (machine / "called").read_text(encoding="utf-8") == "systemctl --user stop aican.service\n"


def test_a_service_uninstalled_is_removed(machine: Path) -> None:
    _ = serviced(machine, "install")
    _ = serviced(machine, "uninstall")
    assert not (machine / "systemd" / "user" / "aican.service").exists()


def test_a_machine_without_systemd_is_told_so(programs: Path) -> None:
    result = serviced(programs.parent, "stop")
    assert (result.exit_code, "systemctl --user stop aican.service failed" in result.stderr) == (1, True)


@dataclass(slots=True)
class Resumes:
    count: int = 0

    def cut(self) -> None: ...
    def pause(self) -> None: ...

    def notify(self, _sentence: str, _kind: str, /) -> None: ...

    def resume(self) -> None:
        self.count += 1


async def unpublished(_event: Event, /) -> None: ...


@pytest.fixture
def session_bus(bus: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", bus)
    return tmp_path


def resumed(home: Path) -> Result:
    config = str(config_with(home, VALID))
    return CliRunner().invoke(aican, ["--config", config, "service", "resume"])


async def resumed_while_served(home: Path) -> tuple[Result, int]:
    orders = Resumes()
    async with opened_local_control(LocalControlSettings(), orders, unpublished):
        result = await anyio.to_thread.run_sync(resumed, home)
    return result, orders.count


@pytest.mark.anyio
async def test_a_resume_reaches_the_running_bridge(session_bus: Path) -> None:
    _, resumes = await resumed_while_served(session_bus)
    assert resumes == 1


@pytest.mark.anyio
async def test_a_resume_says_that_the_conversation_resumes(session_bus: Path) -> None:
    result, _ = await resumed_while_served(session_bus)
    assert "asked the bridge to resume the conversation" in result.output


@pytest.mark.anyio
async def test_without_a_running_bridge_a_resume_fails_with_the_reason(session_bus: Path) -> None:
    result = await anyio.to_thread.run_sync(resumed, session_bus)
    assert (result.exit_code, "no bridge answers as io.github.tin_can_agents.Aican" in result.stderr) == (1, True)


def test_without_a_session_bus_a_resume_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={tmp_path / 'none'}")
    result = resumed(tmp_path)
    assert (result.exit_code, "the session bus cannot be reached" in result.stderr) == (1, True)
