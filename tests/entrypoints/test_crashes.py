import faulthandler
import logging
import threading
from collections.abc import Awaitable, Callable, Iterator
from functools import partial
from pathlib import Path
from typing import final

import anyio
import pytest

from aican.entrypoints.crashes import crash_file_of, watching_crashes, watching_hangs

DUMP = (
    "Fatal Python error: Segmentation fault\n\n"
    "Current thread 0x00007f (most recent call first):\n"
    '  File "whisper.py", line 1'
)


@pytest.fixture(autouse=True)
def faulthandler_back_to_stderr() -> Iterator[None]:
    yield
    faulthandler.enable()


def errors(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.levelno == logging.ERROR]


def watched(crash_file: Path) -> bool:
    with watching_crashes(crash_file):
        return faulthandler.is_enabled()


def test_the_crash_file_sits_next_to_the_log() -> None:
    assert crash_file_of(Path("/var/log/aican/aican.log")) == Path("/var/log/aican/aican.crash")


def test_crashes_are_watched_while_the_bridge_runs(tmp_path: Path) -> None:
    assert watched(tmp_path / "aican.crash")


def test_crashes_are_no_longer_watched_once_it_stops(tmp_path: Path) -> None:
    _ = watched(tmp_path / "aican.crash")
    assert not faulthandler.is_enabled()


def test_a_crash_of_the_previous_run_is_logged_as_an_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    crash_file = tmp_path / "aican.crash"
    _ = crash_file.write_text(DUMP, encoding="utf-8")
    _ = watched(crash_file)
    assert errors(caplog) == [f"the previous run crashed outside Python:\n{DUMP}"]


def test_a_crash_is_logged_only_once(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    crash_file = tmp_path / "aican.crash"
    _ = crash_file.write_text(DUMP, encoding="utf-8")
    _ = watched(crash_file)
    caplog.clear()
    _ = watched(crash_file)
    assert errors(caplog) == []


def test_a_run_without_crash_logs_no_error(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    _ = watched(tmp_path / "aican.crash")
    assert errors(caplog) == []


WAIT = 0.001


@final
class Clock:
    def __init__(self) -> None:
        self._now = 0.0
        self._reads = 0
        self._read = threading.Condition()

    def __call__(self) -> float:
        with self._read:
            self._reads += 1
            self._read.notify_all()
            return self._now

    def block(self, seconds: float) -> None:
        with self._read:
            self._now += seconds
            reads = self._reads
            _ = self._read.wait_for(lambda: self._reads > reads)


def warnings_of(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage().split("\n")[0] for record in caplog.records if record.levelno == logging.WARNING]


async def run_watched(crash_file: Path, run: Callable[[Clock, Callable[[float], None]], Awaitable[None]]) -> None:
    clock = Clock()
    with watching_crashes(crash_file) as watch:
        await watching_hangs(watch, WAIT, partial(run, clock), clock)


async def blocked_then_resumed(clock: Clock, _rewatch: Callable[[float], None]) -> None:
    clock.block(WAIT * 3)
    await anyio.sleep(WAIT)


async def blocked_for_long(clock: Clock, _rewatch: Callable[[float], None]) -> None:
    clock.block(WAIT * 3)
    clock.block(WAIT * 3)
    await anyio.sleep(WAIT)


async def blocked_twice(clock: Clock, _rewatch: Callable[[float], None]) -> None:
    for _ in range(2):
        clock.block(WAIT * 3)
        await anyio.sleep(WAIT)


async def smooth(clock: Clock, _rewatch: Callable[[float], None]) -> None:
    for _ in range(4):
        clock.block(WAIT / 2)
        await anyio.sleep(WAIT)


async def blocked_for_the_wait(clock: Clock, _rewatch: Callable[[float], None]) -> None:
    clock.block(WAIT)
    await anyio.sleep(WAIT)


async def blocked_after_a_longer_wait(clock: Clock, rewatch: Callable[[float], None]) -> None:
    rewatch(WAIT * 10)
    clock.block(WAIT * 3)
    await anyio.sleep(WAIT)


async def blocked_after_a_wait_of_twice_as_long(clock: Clock, rewatch: Callable[[float], None]) -> None:
    rewatch(WAIT * 2)
    clock.block(WAIT * 5)
    await anyio.sleep(WAIT * 2)


@pytest.mark.anyio
async def test_a_blocked_loop_is_logged_as_a_warning_once_it_resumes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_then_resumed)
    assert warnings_of(caplog) == ["the bridge was blocked for over 0.001 s:"]


@pytest.mark.anyio
async def test_each_hang_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_twice)
    assert warnings_of(caplog) == ["the bridge was blocked for over 0.001 s:"] * 2


@pytest.mark.anyio
async def test_the_stack_of_a_blocked_loop_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_then_resumed)
    assert "in block" in caplog.text


@pytest.mark.anyio
async def test_the_stack_of_a_long_hang_is_logged_once(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_for_long)
    assert caplog.text.count(", in block\n") == 1


@pytest.mark.anyio
async def test_a_logged_hang_leaves_the_crash_file_empty(tmp_path: Path) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_then_resumed)
    assert (tmp_path / "aican.crash").read_text(encoding="utf-8") == ""


@pytest.mark.anyio
async def test_a_loop_that_keeps_turning_logs_no_hang(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    await run_watched(tmp_path / "aican.crash", smooth)
    assert warnings_of(caplog) == []


@pytest.mark.anyio
async def test_a_loop_blocked_for_no_longer_than_the_wait_logs_no_hang(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_for_the_wait)
    assert warnings_of(caplog) == []


@pytest.mark.anyio
async def test_a_longer_wait_given_while_running_lets_a_shorter_block_through(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_after_a_longer_wait)
    assert warnings_of(caplog) == []


@pytest.mark.anyio
async def test_a_hang_is_logged_with_the_wait_given_while_running(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    await run_watched(tmp_path / "aican.crash", blocked_after_a_wait_of_twice_as_long)
    assert warnings_of(caplog) == ["the bridge was blocked for over 0.002 s:"]
