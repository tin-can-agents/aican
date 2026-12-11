import sys
from pathlib import Path
from typing import Final

import pytest
from aican_tool_launch.ports import Failed, Launch, Started
from aican_tool_launch_gio.implementation.process.launcher import GioLaunch

pytestmark = pytest.mark.anyio

ENTRY: Final = "/usr/share/applications/vlc.desktop"
ACTION: Final = {"kind": "desktop-launch", "entry": ENTRY, "targets": "uris"}


def song(environment: dict[str, str] | None = None) -> Launch:
    return Launch(action=ACTION, targets=("/home/me/song.ogg",), environment=environment or {})


def program(directory: Path, body: str) -> str:
    path = directory / "gio"
    _ = path.write_text(f"#!{sys.executable}\nimport sys, pathlib, time\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def crowded_environment() -> dict[str, str]:
    return {f"AICAN_TEST_CROWD_{index}": "x" for index in range(20_000)}


def children_named(name: str) -> list[str]:
    pids = [pid for task in Path("/proc/self/task").iterdir() for pid in (task / "children").read_text().split()]
    return [pid for pid in pids if Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip() == name]


async def test_a_launch_runs_gio_with_its_arguments(tmp_path: Path) -> None:
    record = tmp_path / "argv"
    gio = program(tmp_path, f"pathlib.Path({str(record)!r}).write_text(repr(sys.argv[1:]))")
    _ = await GioLaunch(timeout=5.0, program=gio).launch(song())
    assert record.read_text(encoding="utf-8") == repr(["launch", ENTRY, "/home/me/song.ogg"])


async def test_a_launch_tells_gio_the_output_of_the_bridge(tmp_path: Path) -> None:
    record = tmp_path / "sink"
    gio = program(tmp_path, f"import os; pathlib.Path({str(record)!r}).write_text(os.environ['PULSE_SINK'])")
    _ = await GioLaunch(timeout=5.0, program=gio).launch(song({"PULSE_SINK": "aican"}))
    assert record.read_text(encoding="utf-8") == "aican"


async def test_a_launch_keeps_the_environment_of_the_bridge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TEST_DISPLAY", ":1")
    record = tmp_path / "display"
    gio = program(tmp_path, f"import os; pathlib.Path({str(record)!r}).write_text(os.environ['AICAN_TEST_DISPLAY'])")
    _ = await GioLaunch(timeout=5.0, program=gio).launch(song({"PULSE_SINK": "aican"}))
    assert record.read_text(encoding="utf-8") == ":1"


async def test_a_launch_that_succeeds_is_done(tmp_path: Path) -> None:
    assert await GioLaunch(timeout=5.0, program=program(tmp_path, "print('noise')")).launch(song()) == Started()


async def test_a_launch_is_done_once_gio_ends_while_the_application_it_started_keeps_its_error_stream(
    tmp_path: Path,
) -> None:
    gio = program(
        tmp_path, "import subprocess; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(10)'])"
    )
    assert await GioLaunch(timeout=2.0, program=gio).launch(song()) == Started()


async def test_a_launch_gio_refuses_says_what_gio_said(tmp_path: Path) -> None:
    gio = program(tmp_path, "sys.stderr.write('gio: file not found\\n'); sys.exit(1)")
    assert await GioLaunch(timeout=5.0, program=gio).launch(song()) == Failed(reason="gio: file not found")


async def test_a_launch_failing_silently_gives_gios_exit_code(tmp_path: Path) -> None:
    gio = program(tmp_path, "sys.exit(2)")
    assert await GioLaunch(timeout=5.0, program=gio).launch(song()) == Failed(reason="gio launch ended with code 2")


async def test_a_gio_that_never_ends_fails_in_time(tmp_path: Path) -> None:
    gio = program(tmp_path, "time.sleep(30)")
    assert await GioLaunch(timeout=0.02, program=gio).launch(song()) == Failed(reason="gio did not answer in time")


async def test_a_gio_cut_short_while_it_starts_leaves_no_process_behind(tmp_path: Path) -> None:
    gio = program(tmp_path, "time.sleep(30)")
    _ = await GioLaunch(timeout=0.0001, program=gio).launch(song(crowded_environment()))
    assert children_named("gio") == []


async def test_a_missing_gio_says_so(tmp_path: Path) -> None:
    outcome = await GioLaunch(timeout=5.0, program=str(tmp_path / "absent")).launch(song())
    assert outcome == Failed(reason=f"gio cannot be run: [Errno 2] No such file or directory: '{tmp_path / 'absent'}'")


async def test_a_command_that_is_no_desktop_entry_is_not_launched() -> None:
    other = Launch(action={"kind": "program-launch"}, targets=(), environment={})
    assert await GioLaunch(timeout=5.0, program="gio").launch(other) == Failed(
        reason="this command launches no desktop entry"
    )
