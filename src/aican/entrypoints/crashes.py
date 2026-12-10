import faulthandler
import logging
import os
import sys
import threading
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, TextIO

import anyio

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Generator
    from pathlib import Path


logger = logging.getLogger(__name__)

BEATS_PER_WAIT = 4


@dataclass(frozen=True, slots=True, kw_only=True)
class Watch:
    file: Path
    stream: TextIO


def crash_file_of(log_file: Path) -> Path:
    return log_file.with_suffix(".crash")


def _dump_of(watch: Watch) -> str:
    return watch.file.read_text(encoding="utf-8").strip() if watch.file.exists() else ""


def _empty(watch: Watch) -> None:
    descriptor = watch.stream.fileno()
    os.ftruncate(descriptor, 0)
    _ = os.lseek(descriptor, 0, os.SEEK_SET)


def _report_previous(crash_file: Path) -> None:
    dump = crash_file.read_text(encoding="utf-8").strip() if crash_file.exists() else ""
    if dump:
        logger.error("the previous run crashed outside Python:\n%s", dump)


@contextmanager
def watching_crashes(crash_file: Path) -> Generator[Watch]:
    _report_previous(crash_file)
    with crash_file.open("w", encoding="utf-8") as stream:
        faulthandler.enable(stream, all_threads=True)
        try:
            yield Watch(file=crash_file, stream=stream)
        finally:
            faulthandler.disable()


def _report_hang(watch: Watch, after: float) -> None:
    dump = _dump_of(watch)
    if dump:
        logger.warning("the bridge was blocked for over %g s:\n%s", after, dump)
        _empty(watch)


@dataclass(slots=True, kw_only=True)
class _Hang:
    watch: Watch
    after: float
    beat: float
    dumped: bool
    stopped: threading.Event

    def rearm(self) -> None:
        self.beat = time.monotonic()
        self.dumped = False

    def rewatch(self, after: float) -> None:
        self.after = after
        self.rearm()


def _stacks() -> str:
    names = {thread.ident: thread.name for thread in threading.enumerate()}
    return "\n".join(
        f"Thread {ident:#x} ({names.get(ident, 'unnamed')}):\n{''.join(traceback.format_stack(frame))}"
        for ident, frame in sys._current_frames().items()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
    )


def _watch(hang: _Hang, started: Callable[[], None]) -> None:
    anyio.from_thread.run_sync(started)
    while not hang.stopped.wait(hang.after / BEATS_PER_WAIT):
        if not hang.dumped and time.monotonic() - hang.beat > hang.after:
            _ = os.write(hang.watch.stream.fileno(), _stacks().encode())
            hang.dumped = True


async def _beat(hang: _Hang) -> None:
    while True:
        await anyio.sleep(hang.after / BEATS_PER_WAIT)
        _report_hang(hang.watch, hang.after)
        hang.rearm()


async def watching_hangs(watch: Watch, after: float, run: Callable[[Callable[[float], None]], Awaitable[None]]) -> None:
    hang = _Hang(watch=watch, after=after, beat=time.monotonic(), dumped=False, stopped=threading.Event())
    async with anyio.create_task_group() as tasks:
        watched = anyio.Event()
        _ = tasks.start_soon(_beat, hang)
        _ = tasks.start_soon(anyio.to_thread.run_sync, _watch, hang, watched.set)
        await watched.wait()
        try:
            await run(hang.rewatch)
        finally:
            hang.stopped.set()
        tasks.cancel_scope.cancel()
