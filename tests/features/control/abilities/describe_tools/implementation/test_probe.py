import os
import stat
from pathlib import Path

import anyio
import pytest
from anyio.streams.memory import MemoryObjectSendStream

from aican.features.control.abilities.describe_tools.implementation.probe import (
    LARGEST_ANSWER,
    neutral_environment,
    probe,
)

pytestmark = pytest.mark.anyio

PATIENCE = 10.0


def program(directory: Path, body: str) -> str:
    path = directory / "fake-tool"
    _ = path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


async def test_the_answer_of_a_program_that_succeeds_is_its_output(tmp_path: Path) -> None:
    assert await probe([program(tmp_path, 'echo "$1"'), "start"], environment={}) == "start\n"


async def test_a_program_that_fails_gives_no_answer(tmp_path: Path) -> None:
    assert await probe([program(tmp_path, "echo start; exit 1")], environment={}) is None


async def test_a_missing_program_gives_no_answer(tmp_path: Path) -> None:
    assert await probe([str(tmp_path / "missing")], environment={}) is None


async def heard_once_cancelled(
    child_output: Path, scope: anyio.CancelScope, heard: MemoryObjectSendStream[bytes]
) -> None:
    async with heard, await anyio.open_file(child_output, "rb") as output:
        scope.cancel()
        await heard.send(await output.read())


async def left_by_a_cancelled_probe(tool: str, child_output: Path) -> bytes:
    scope = anyio.CancelScope()
    sending, receiving = anyio.create_memory_object_stream[bytes](1)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(heard_once_cancelled, child_output, scope, sending)
        with scope:
            _ = await probe([tool], environment={})
    with receiving:
        return receiving.receive_nowait()


async def test_a_cancelled_program_is_killed_with_its_children(tmp_path: Path) -> None:
    child_output = tmp_path / "child-output"
    os.mkfifo(child_output)
    tool = program(tmp_path, f"(sleep 30; echo survived) > {child_output} & sleep 30")
    with anyio.fail_after(PATIENCE):
        assert await left_by_a_cancelled_probe(tool, child_output) == b""


async def test_an_answer_larger_than_a_mebibyte_is_refused(tmp_path: Path) -> None:
    tool = program(tmp_path, f"head -c {LARGEST_ANSWER + 1} /dev/zero; sleep 30")
    with anyio.fail_after(PATIENCE):
        assert await probe([tool], environment={}) is None


async def test_an_answer_of_a_mebibyte_is_kept(tmp_path: Path) -> None:
    answer = await probe([program(tmp_path, f"head -c {LARGEST_ANSWER} /dev/zero")], environment={})
    assert answer == "\0" * LARGEST_ANSWER


async def test_a_program_reads_nothing_from_its_input(tmp_path: Path) -> None:
    with anyio.fail_after(PATIENCE):
        assert await probe([program(tmp_path, "cat")], environment={}) == ""


async def test_a_program_runs_in_an_empty_directory(tmp_path: Path) -> None:
    assert await probe([program(tmp_path, "ls -A")], environment={}) == ""


async def test_a_program_sees_only_the_neutral_environment_and_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SECRET_TOKEN", "hidden")
    tool = program(tmp_path, 'printf \'%s|%s|%s\' "${SECRET_TOKEN-unset}" "$ASKED" "$NO_COLOR"')
    assert await probe([tool], environment={"ASKED": "yes"}) == "unset|yes|1"


def test_the_neutral_environment_keeps_the_path_and_the_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("HOME", "/home/someone")
    monkeypatch.setenv("DISPLAY", ":0")
    assert neutral_environment() == {
        "PATH": "/usr/bin",
        "HOME": "/home/someone",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }


def test_the_neutral_environment_leaves_out_what_is_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HOME")
    assert "HOME" not in neutral_environment()
