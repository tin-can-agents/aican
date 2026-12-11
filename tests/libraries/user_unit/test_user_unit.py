from pathlib import Path

import pytest

from aican.libraries.user_unit.user_unit import (
    CommandFailed,
    installed,
    literal,
    quoted,
    stopped,
    uninstalled,
)

pytestmark = pytest.mark.anyio

NAME = "example.service"
TEXT = "[Service]\nExecStart=/bin/true\n"


class Machine:
    def __init__(self, home: Path) -> None:
        self.home: Path = home
        self.programs: Path = home / "programs"
        self.called: Path = home / "called"
        self.programs.mkdir()

    def has(self, program: str, *, failing: str = "", saying: str = "") -> None:
        script = self.programs / program
        lines = (
            "#!/bin/sh",
            f'echo "{program} $*" >> "{self.called}"',
            f'case "$*" in "{failing}") echo "{saying}" >&2; exit 1;; esac',
            "",
        )
        _ = script.write_text("\n".join(lines), encoding="utf-8")
        script.chmod(0o755)

    @property
    def unit(self) -> Path:
        return self.home / "systemd" / "user" / NAME

    @property
    def calls(self) -> list[str]:
        return self.called.read_text(encoding="utf-8").splitlines() if self.called.exists() else []


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    machine = Machine(tmp_path)
    monkeypatch.setenv("PATH", str(machine.programs))
    return machine


@pytest.fixture
def systemd(machine: Machine) -> Machine:
    machine.has("systemctl")
    machine.has("loginctl")
    return machine


async def with_the_unit(machine: Machine) -> None:
    assert await installed(machine.unit, TEXT) is None
    machine.called.unlink()


async def test_an_installed_unit_is_written(systemd: Machine) -> None:
    _ = await installed(systemd.unit, TEXT)
    assert systemd.unit.read_text(encoding="utf-8") == TEXT


async def test_an_installed_unit_is_enabled_and_starts_without_a_login(systemd: Machine) -> None:
    _ = await installed(systemd.unit, TEXT)
    assert systemd.calls == [
        "systemctl --user daemon-reload",
        f"systemctl --user enable {NAME}",
        "loginctl enable-linger",
    ]


async def test_a_unit_installed_again_replaces_the_one_before(systemd: Machine) -> None:
    _ = await installed(systemd.unit, "before")
    _ = await installed(systemd.unit, TEXT)
    assert systemd.unit.read_text(encoding="utf-8") == TEXT


async def test_an_installation_stops_at_the_first_command_that_fails(machine: Machine) -> None:
    machine.has("systemctl", failing=f"--user enable {NAME}", saying="Access denied")
    assert await installed(machine.unit, TEXT) == CommandFailed(
        command=("systemctl", "--user", "enable", NAME), reason="Access denied"
    )


async def test_a_command_that_fails_silently_is_told_by_its_status(machine: Machine) -> None:
    machine.has("systemctl", failing=f"--user stop {NAME}")
    assert await stopped(machine.unit) == CommandFailed(
        command=("systemctl", "--user", "stop", NAME), reason="exit status 1"
    )


async def test_a_machine_without_systemd_is_told(machine: Machine) -> None:
    assert await stopped(machine.unit) == CommandFailed(
        command=("systemctl", "--user", "stop", NAME), reason="No such file or directory"
    )


async def test_a_stopped_unit_is_stopped(systemd: Machine) -> None:
    assert (await stopped(systemd.unit), systemd.calls) == (None, [f"systemctl --user stop {NAME}"])


async def test_an_uninstalled_unit_is_stopped_and_disabled(systemd: Machine) -> None:
    await with_the_unit(systemd)
    _ = await uninstalled(systemd.unit)
    assert systemd.calls == [f"systemctl --user disable --now {NAME}", "systemctl --user daemon-reload"]


async def test_an_uninstalled_unit_is_removed(systemd: Machine) -> None:
    await with_the_unit(systemd)
    _ = await uninstalled(systemd.unit)
    assert not systemd.unit.exists()


async def test_a_unit_that_cannot_be_disabled_is_kept(systemd: Machine) -> None:
    await with_the_unit(systemd)
    systemd.has("systemctl", failing=f"--user disable --now {NAME}", saying="Access denied")
    _ = await uninstalled(systemd.unit)
    assert systemd.unit.exists()


def test_a_value_is_read_as_it_is_written() -> None:
    assert literal("/home/100%/bin") == "/home/100%%/bin"


def test_a_quoted_value_keeps_its_spaces_quotes_and_backslashes() -> None:
    assert quoted(r'a b"c\d%') == r'"a b\"c\\d%%"'
