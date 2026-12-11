import os
import sys
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_tool_call.ports import Call, Done, Failed, Outcome
from aican_tool_call_argv.implementation.process.program import ProgramCalls

pytestmark = pytest.mark.anyio

PATIENCE: Final = 20.0
FOREVER: Final = "import time; time.sleep(60)"
CHILD_FOREVER: Final = (
    "import subprocess, sys, time;"
    "pipe = open(sys.argv[1], 'w');"
    "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdout=pipe);"
    "pipe.write('x');"
    "pipe.flush();"
    "time.sleep(60)"
)


async def ran(script: str, *words: str, patience: float = PATIENCE) -> Outcome:
    action = {"kind": "argv", "argv": [sys.executable, "-c", script, *words]}
    return await ProgramCalls(timeout=patience).call(Call(action=action, parameters={}, arguments={}, instance=None))


async def test_a_program_is_run_with_its_words_as_they_are(tmp_path: Path) -> None:
    written = tmp_path / "written"
    words = ("a b", "$HOME", "; true", "*")
    _ = await ran("import pathlib, sys; pathlib.Path(sys.argv[1]).write_text(repr(sys.argv[2:]))", str(written), *words)
    assert written.read_text(encoding="utf-8") == repr(list(words))


async def test_a_program_that_ends_well_is_done() -> None:
    assert await ran("print('hello')") == Done(value=None)


async def test_a_program_reads_nothing() -> None:
    assert await ran("import sys; sys.exit(len(sys.stdin.read()))") == Done(value=None)


async def test_a_program_that_fails_gives_its_last_line() -> None:
    assert await ran("raise SystemExit('no such pull request')") == Failed(
        reason=f"{sys.executable} ended with code 1: no such pull request"
    )


async def test_only_the_end_of_what_a_program_wrote_is_read() -> None:
    assert await ran("import sys; sys.exit('x' * 100000 + '\\nthe end')") == Failed(
        reason=f"{sys.executable} ended with code 1: the end"
    )


async def test_a_program_that_never_ends_fails_in_time() -> None:
    assert await ran(FOREVER, patience=0.2) == Failed(reason=f"{sys.executable} did not end within 0.2 s")


async def test_what_a_program_started_ends_with_it(tmp_path: Path) -> None:
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(ran, CHILD_FOREVER, str(fifo))
        async with await anyio.open_file(fifo) as held:
            started = await held.read(1)
            tasks.cancel_scope.cancel()
            with anyio.CancelScope(shield=True):
                assert (started, await held.read()) == ("x", "")


async def test_a_program_that_is_not_there_fails(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing")
    call = Call(action={"kind": "argv", "argv": [missing]}, parameters={}, arguments={}, instance=None)
    assert await ProgramCalls(timeout=PATIENCE).call(call) == Failed(
        reason=f"{missing} cannot be run: No such file or directory"
    )


async def test_a_command_of_another_kind_runs_nothing() -> None:
    call = Call(action={"kind": "mcp-tool"}, parameters={}, arguments={}, instance=None)
    assert await ProgramCalls(timeout=PATIENCE).call(call) == Failed(reason="this command is not a program to run")
