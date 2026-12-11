import os
import sys
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_tool_launch.ports import Failed, Launch, Started
from aican_tool_launch_setsid.implementation.process.launcher import SetsidLaunch

pytestmark = pytest.mark.anyio

SINK: Final[dict[str, str]] = {"PULSE_SINK": "aican"}


def program(path: Path, body: str) -> str:
    _ = path.write_text(f"#!{sys.executable}\nimport os, sys, pathlib, time\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def fifo(path: Path) -> Path:
    os.mkfifo(path)
    return path


def recording(directory: Path) -> str:
    record = fifo(directory / "record")
    written = f"pathlib.Path({str(record)!r}).write_text(repr([sys.argv[1:], os.environ.get('PULSE_SINK')]))"
    return program(directory / "player", written)


def started(player: str, *targets: str, environment: dict[str, str] = SINK) -> Launch:
    action = {"kind": "program-launch", "argv": [player, "--control", "dbus"]}
    return Launch(action=action, targets=targets, environment=environment)


def crowded_environment() -> dict[str, str]:
    return {f"AICAN_TEST_CROWD_{index}": "x" for index in range(20_000)}


def children_named(name: str) -> list[str]:
    pids = [pid for task in Path("/proc/self/task").iterdir() for pid in (task / "children").read_text().split()]
    return [pid for pid in pids if Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip() == name]


async def heard(path: Path) -> str:
    return await anyio.Path(path).read_text(encoding="utf-8")


async def test_a_declared_launch_runs_its_program_with_the_targets_after_its_arguments(tmp_path: Path) -> None:
    _ = await SetsidLaunch(timeout=5.0, program="setsid").launch(started(recording(tmp_path), "/home/me/song.ogg"))
    assert await heard(tmp_path / "record") == repr([["--control", "dbus", "/home/me/song.ogg"], "aican"])


async def test_a_declared_launch_is_told_no_output_when_none_is_given(tmp_path: Path) -> None:
    _ = await SetsidLaunch(timeout=5.0, program="setsid").launch(started(recording(tmp_path), environment={}))
    assert await heard(tmp_path / "record") == repr([["--control", "dbus"], None])


async def test_a_declared_launch_keeps_the_environment_of_the_bridge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_TEST_DISPLAY", ":1")
    record = fifo(tmp_path / "display")
    written = f"pathlib.Path({str(record)!r}).write_text(os.environ['AICAN_TEST_DISPLAY'])"
    _ = await SetsidLaunch(timeout=5.0, program="setsid").launch(started(program(tmp_path / "player", written)))
    assert await heard(record) == ":1"


async def test_a_declared_launch_is_done_without_waiting_for_its_program_to_end(tmp_path: Path) -> None:
    release = tmp_path / "release"
    player = program(tmp_path / "player", f"while not pathlib.Path({str(release)!r}).exists(): time.sleep(0.01)")
    with anyio.fail_after(5):
        outcome = await SetsidLaunch(timeout=5.0, program="setsid").launch(started(player))
    _ = release.write_text("", encoding="utf-8")
    assert outcome == Started()


async def test_a_declared_launch_whose_program_is_missing_says_so(tmp_path: Path) -> None:
    missing = str(tmp_path / "absent")
    assert await SetsidLaunch(timeout=5.0, program="setsid").launch(started(missing)) == Failed(
        reason=f"{missing} is not installed"
    )


async def test_a_missing_setsid_says_so(tmp_path: Path) -> None:
    absent = str(tmp_path / "absent")
    outcome = await SetsidLaunch(timeout=5.0, program=absent).launch(started(recording(tmp_path)))
    assert outcome == Failed(reason=f"setsid cannot be run: [Errno 2] No such file or directory: '{absent}'")


async def test_a_setsid_that_fails_gives_its_exit_code(tmp_path: Path) -> None:
    setsid = program(tmp_path / "setsid", "sys.exit(3)")
    outcome = await SetsidLaunch(timeout=5.0, program=setsid).launch(started(recording(tmp_path)))
    assert outcome == Failed(reason="setsid ended with code 3")


async def test_a_setsid_that_never_ends_fails_in_time(tmp_path: Path) -> None:
    setsid = program(tmp_path / "setsid", "time.sleep(30)")
    outcome = await SetsidLaunch(timeout=0.02, program=setsid).launch(started(recording(tmp_path)))
    assert outcome == Failed(reason="setsid did not answer in time")


async def test_a_setsid_cut_short_while_it_starts_leaves_no_process_behind(tmp_path: Path) -> None:
    setsid = program(tmp_path / "setsid", "time.sleep(30)")
    start = SetsidLaunch(timeout=0.0001, program=setsid)
    _ = await start.launch(started(recording(tmp_path), environment=crowded_environment()))
    assert children_named("setsid") == []


async def test_a_command_that_is_no_program_is_not_launched() -> None:
    other = Launch(action={"kind": "desktop-launch"}, targets=(), environment={})
    assert await SetsidLaunch(timeout=5.0, program="setsid").launch(other) == Failed(
        reason="this command launches no program"
    )
