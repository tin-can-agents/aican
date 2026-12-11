from importlib.resources import files
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_speech_openai.implementation.process.local_server import SCRIPT, LocalServer

pytestmark = pytest.mark.anyio

START: Final = "start --no-block --owned"


def script(folder: Path, body: str = "") -> Path:
    path = folder / "server.sh"
    _ = path.write_text(f'#!/bin/sh\necho "$@" >> "{folder}/asked"\n{body}\n', encoding="utf-8")
    path.chmod(0o755)
    return path


def asked(folder: Path) -> list[str]:
    log = folder / "asked"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def test_the_script_is_read_from_the_resources_of_the_installed_package() -> None:
    assert files("aican_speech_openai").joinpath("resources", "voxtral.sh").read_text(encoding="utf-8") == (
        SCRIPT.read_text(encoding="utf-8")
    )


def test_the_locked_project_of_the_server_ships_with_its_script() -> None:
    assert (SCRIPT.with_name("pyproject.toml").is_file(), SCRIPT.with_name("uv.lock").is_file()) == (True, True)


async def test_a_start_asks_for_a_server_the_bridge_owns_without_waiting_for_it(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path))

    assert await server.start() is None
    assert asked(tmp_path) == [START]


async def test_the_last_holder_releases_a_launched_server(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path))

    async with server.held(launch=True):
        pass

    assert asked(tmp_path) == ["release"]


async def test_a_server_that_was_not_to_launch_is_left_alone(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path))

    async with server.held(launch=False):
        pass

    assert asked(tmp_path) == []


@pytest.mark.parametrize("next_one_launches", [True, False])
async def test_a_server_the_next_instance_uses_is_kept(tmp_path: Path, *, next_one_launches: bool) -> None:
    server = LocalServer(script(tmp_path))
    old, new = server.held(launch=True), server.held(launch=next_one_launches)

    await old.__aenter__()
    await new.__aenter__()
    _ = await old.__aexit__(None, None, None)
    kept = asked(tmp_path)
    _ = await new.__aexit__(None, None, None)

    assert (kept, asked(tmp_path)) == ([], ["release"])


async def test_a_script_that_fails_gives_its_reason(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path, "echo not installed >&2; exit 1"))

    assert await server.start() == "not installed"


async def test_a_missing_script_gives_its_reason(tmp_path: Path) -> None:
    server = LocalServer(tmp_path / "absent.sh")

    assert "absent.sh" in str(await server.start())


async def test_a_release_that_fails_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    server = LocalServer(script(tmp_path, "echo no bus >&2; exit 1"))

    async with server.held(launch=True):
        pass

    assert "could not be released: no bus" in caplog.text


async def test_waiting_for_a_server_that_comes_up_gives_no_reason(tmp_path: Path) -> None:
    assert (await LocalServer(script(tmp_path)).up(), asked(tmp_path)) == (None, ["wait"])


async def test_waiting_for_a_server_whose_unit_stops_gives_the_reason(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path, "echo its unit has stopped >&2; exit 1"))

    assert await server.up() == "its unit has stopped"


SYSTEMCTL: Final = """
case "$2" in
  is-active) state="$(head -n 1 states)"; sed -i '1{$!d}' states; echo "$state" ;;
  show) cat job ;;
esac
"""


class Machine:
    def __init__(self, folder: Path, *states: str, job: str = "", free: str = "12000", installed: bool = True) -> None:
        self.folder: Path = folder
        _ = (folder / "states").write_text("".join(f"{state}\n" for state in states), encoding="utf-8")
        _ = (folder / "job").write_text(job, encoding="utf-8")
        self._command("systemctl", SYSTEMCTL)
        self._command("systemd-run", "")
        self._command("sleep", "")
        self._command("uv", "echo /models/voxtral" if installed else "exit 1")
        self._command("nvidia-smi", f"echo {free}" if free else "exit 9")

    def _command(self, name: str, body: str) -> None:
        path = self.folder / name
        _ = path.write_text(f'#!/bin/bash\necho "{name} $*" >> asked\n{body}\n', encoding="utf-8")
        path.chmod(0o755)

    async def voxtral(self, *arguments: str) -> tuple[int, str]:
        environment = {"PATH": f"{self.folder}:/usr/bin:/bin", "HOME": str(self.folder)}
        with anyio.fail_after(30.0):
            done = await anyio.run_process([SCRIPT, *arguments], check=False, cwd=self.folder, env=environment)
        return done.returncode, done.stderr.decode()

    def launched(self) -> list[str]:
        return [line for line in asked(self.folder) if line.startswith("systemd-run")]


async def test_a_unit_that_comes_up_ends_the_wait(tmp_path: Path) -> None:
    assert await Machine(tmp_path, "inactive", "activating", "deactivating", "active").voxtral("wait") == (0, "")


async def test_a_unit_that_has_stopped_ends_the_wait_with_where_to_look(tmp_path: Path) -> None:
    status, said = await Machine(tmp_path, "inactive", "activating", "failed").voxtral("wait")
    assert (status, "has stopped" in said, f"{SCRIPT} logs" in said) == (1, True, True)


async def test_a_unit_queued_to_start_is_waited_for(tmp_path: Path) -> None:
    states = ("inactive", "inactive", "inactive", "active")
    assert await Machine(tmp_path, *states, job="412").voxtral("wait") == (0, "")


async def test_a_start_restarts_a_server_that_crashes_a_few_times_at_most(tmp_path: Path) -> None:
    machine = Machine(tmp_path, "inactive")
    _ = await machine.voxtral("start")
    (unit,) = machine.launched()
    assert [each for each in unit.split() if "Restart" in each or "StartLimit" in each] == [
        "--property=Restart=on-failure",
        "--property=RestartSec=5",
        "--property=StartLimitIntervalSec=3600",
        "--property=StartLimitBurst=3",
    ]


async def test_a_start_on_a_gpu_without_enough_free_memory_fails_at_once_saying_what_to_do(tmp_path: Path) -> None:
    machine = Machine(tmp_path, "inactive", free="4000")
    status, said = await machine.voxtral("start")
    assert (status, "4000 MiB" in said, "nvidia-smi" in said, machine.launched()) == (1, True, True, [])


async def test_a_start_on_the_emptiest_of_several_gpus_goes_on(tmp_path: Path) -> None:
    machine = Machine(tmp_path, "inactive", free="4000; echo 16000")
    _ = await machine.voxtral("start")
    assert len(machine.launched()) == 1


async def test_a_start_that_cannot_ask_for_the_free_memory_goes_on(tmp_path: Path) -> None:
    machine = Machine(tmp_path, "inactive", free="")
    _ = await machine.voxtral("start")
    assert len(machine.launched()) == 1


async def test_a_start_without_the_model_fails_at_once_saying_what_to_do(tmp_path: Path) -> None:
    machine = Machine(tmp_path, "inactive", installed=False)
    status, said = await machine.voxtral("start")
    assert (status, f"run {SCRIPT} install" in said, machine.launched()) == (1, True, [])


async def test_a_start_waits_for_a_unit_that_is_stopping(tmp_path: Path) -> None:
    machine = Machine(tmp_path, "deactivating")
    _ = await machine.voxtral("start")
    assert [line.split()[0:3] for line in asked(tmp_path) if "stop" in line or line.startswith("systemd-run")] == [
        ["systemctl", "--user", "stop"],
        ["systemd-run", "--user", "--unit=aican-voxtral"],
    ]
