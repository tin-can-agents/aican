import fcntl
import signal
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import click
from click.testing import CliRunner, Result

from aican.entrypoints.commands.running_bridge import signalled


@click.command()
def signalling() -> None:
    _ = signalled(signal.SIGHUP)


def pid_file(runtime: Path) -> Path:
    return runtime / "aican" / "bridge.pid"


def signalled_by(runtime: Path) -> Result:
    return CliRunner().invoke(signalling, [], env={"XDG_RUNTIME_DIR": str(runtime)})


def test_no_bridge_is_reached_without_a_pid_file(tmp_path: Path) -> None:
    result = signalled_by(tmp_path)
    assert (result.exit_code, f"no bridge runs: no PID file at {pid_file(tmp_path)}" in result.output) == (1, True)


def test_no_bridge_is_reached_through_a_pid_file_left_by_one_that_ended(tmp_path: Path) -> None:
    path = pid_file(tmp_path)
    path.parent.mkdir()
    _ = path.write_text("4242\n", encoding="utf-8")
    result = signalled_by(tmp_path)
    assert (result.exit_code, "left by a bridge that has ended" in result.output) == (1, True)


@contextmanager
def locked(path: Path) -> Generator[None]:
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def test_a_bridge_still_starting_is_asked_to_be_waited_for(tmp_path: Path) -> None:
    path = pid_file(tmp_path)
    path.parent.mkdir()
    with locked(path):
        result = signalled_by(tmp_path)
    assert (result.exit_code, "still starting" in result.output) == (1, True)
