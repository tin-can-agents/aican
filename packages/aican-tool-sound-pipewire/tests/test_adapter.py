import json
import os
import shutil
import signal
import stat
import sys
from collections.abc import Callable
from contextlib import aclosing
from pathlib import Path
from typing import cast

import anyio
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_kernel.events import Failed
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, said_nothing
from aican_testing.tool_sound_conformance import ToolSoundConformance
from aican_tool_sound.entries import Entry
from aican_tool_sound.ports import ToolSound
from aican_tool_sound_pipewire.adapter import PipeWireToolSoundAdapter

pytestmark = pytest.mark.anyio

PATIENCE = 5.0
NAME = "aican-tests"
SINK = json.dumps({"media.class": "Audio/Sink", "node.name": f"{NAME}.programs"})
EVERY_TARGET = {entry.value: f"alsa_output.{entry.value}" for entry in Entry}
BY_ENTRY = r"""case "$*" in *aican-tests.alarm*) printf '\002\000';; *) printf '\001\000';; esac; exec sleep 60"""


def program(directory: Path, script: str) -> str:
    path = directory / "pw-record"
    _ = path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


def is_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def context(bus: Bus | None = None) -> Context:
    return Context(brick="tool_sound", clock=anyio.current_time, publish=(bus or Bus(buffer=8)).publish, section=dict)


class TestPipeWireConforms(ToolSoundConformance, AdapterConformance):
    @pytest.fixture
    def tool_sound_adapter(self) -> PipeWireToolSoundAdapter:
        return PipeWireToolSoundAdapter()

    @pytest.fixture
    def tool_sound_section(self, tmp_path: Path) -> Section:
        return {"program": program(tmp_path, r"while true; do printf '\001\000'; sleep 0.02; done"), "sink": NAME}

    @pytest.fixture
    def adapter(self, tool_sound_adapter: PipeWireToolSoundAdapter) -> PipeWireToolSoundAdapter:
        return tool_sound_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing

    @pytest.fixture
    def section(self, tool_sound_section: Section) -> Section:
        return tool_sound_section


async def heard_from(script: str, tmp_path: Path, count: int, entry: Entry = Entry.PROGRAMS) -> list[bytes]:
    chunks: list[bytes] = []
    async with PipeWireToolSoundAdapter().opened(
        {"program": program(tmp_path, script), "sink": NAME}, context()
    ) as sound:
        with anyio.fail_after(PATIENCE):
            async with aclosing(sound.heard(entry)) as stream:
                async for chunk in stream:
                    chunks.append(chunk)
                    if len(chunks) == count:
                        break
    return chunks


async def test_what_the_recorder_writes_is_heard(tmp_path: Path) -> None:
    assert await heard_from(r"printf '\001\000\002\000'; exec sleep 60", tmp_path, 1) == [b"\x01\x00\x02\x00"]


async def test_each_entry_is_heard_from_the_recorder_of_its_own_output(tmp_path: Path) -> None:
    heard = (
        await heard_from(BY_ENTRY, tmp_path, 1, Entry.ALARM),
        await heard_from(BY_ENTRY, tmp_path, 1, Entry.PROGRAMS),
    )
    assert heard == ([b"\x02\x00"], [b"\x01\x00"])


async def test_no_recorder_starts_for_an_entry_nobody_hears(tmp_path: Path) -> None:
    section = {"program": program(tmp_path, f"touch {tmp_path}/started; exec sleep 60"), "sink": NAME}
    async with PipeWireToolSoundAdapter().opened(section, context()):
        await anyio.sleep(0.2)
    assert not (tmp_path / "started").exists()


async def heard_over_two_writes(tmp_path: Path) -> list[bytes]:
    go_on = tmp_path / "go-on"
    os.mkfifo(go_on)
    script = rf"printf '\001\000\002'; read line < {go_on}; printf '\000'; exec sleep 60"
    async with PipeWireToolSoundAdapter().opened(
        {"program": program(tmp_path, script), "sink": NAME}, context()
    ) as sound:
        with anyio.fail_after(PATIENCE):
            async with aclosing(sound.heard(Entry.PROGRAMS)) as stream:
                first = await anext(stream)
                async with await anyio.open_file(go_on, "w") as release:
                    _ = await release.write("\n")
                return [first, await anext(stream)]


async def test_a_sample_cut_between_two_chunks_is_heard_whole(tmp_path: Path) -> None:
    assert await heard_over_two_writes(tmp_path) == [b"\x01\x00", b"\x02\x00"]


async def test_a_chunk_of_half_a_sample_is_not_heard_alone(tmp_path: Path) -> None:
    script = r"printf '\001'; sleep 0.02; printf '\000\002\000'; exec sleep 60"
    assert await heard_from(script, tmp_path, 1) == [b"\x01\x00\x02\x00"]


async def consumed(sound: ToolSound, heard: list[bytes], first: anyio.Event) -> None:
    async for chunk in sound.heard(Entry.PROGRAMS):
        heard.append(chunk)
        first.set()


async def test_nothing_is_told_when_the_adapter_closes_while_the_sound_is_heard(tmp_path: Path) -> None:
    bus = Bus(buffer=8)
    section = {"program": program(tmp_path, r"printf '\001\000'; exec sleep 60"), "sink": NAME}
    heard: list[bytes] = []
    async with bus.subscribed(Failed) as failures:
        async with (
            anyio.create_task_group() as tasks,
            PipeWireToolSoundAdapter().opened(section, context(bus)) as sound,
        ):
            first = anyio.Event()
            _ = tasks.start_soon(consumed, sound, heard, first)
            with anyio.fail_after(PATIENCE):
                await first.wait()
        assert heard == [b"\x01\x00"]
        with pytest.raises(anyio.WouldBlock):
            _ = failures.receive_nowait()


async def test_a_recorder_that_ends_by_itself_is_told_on_the_bus(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    bus = Bus(buffer=8)
    section = {"program": program(tmp_path, "echo 'no target' >&2; exit 3"), "sink": NAME}
    async with bus.subscribed(Failed) as failures, PipeWireToolSoundAdapter().opened(section, context(bus)) as sound:
        with anyio.fail_after(PATIENCE):
            assert [chunk async for chunk in sound.heard(Entry.ALARM)] == []
            failure = await failures.receive()
    assert (failure.brick, failure.problem.category, failure.problem.message, failure.problem.detail) == (
        "tool_sound",
        Category.STOPPED_WHILE_RUNNING,
        "the capture of the alarm ended",
        "code 3: no target",
    )
    assert "the capture of the alarm ended: code 3: no target" in caplog.text


async def test_a_missing_recorder_program_is_told_on_the_bus(tmp_path: Path) -> None:
    bus = Bus(buffer=8)
    section = {"program": str(tmp_path / "missing"), "sink": NAME}
    async with bus.subscribed(Failed) as failures, PipeWireToolSoundAdapter().opened(section, context(bus)) as sound:
        with anyio.fail_after(PATIENCE):
            assert [chunk async for chunk in sound.heard(Entry.PROGRAMS)] == []
            failure = await failures.receive()
    assert failure.problem.category is Category.STOPPED_WHILE_RUNNING


async def test_a_missing_guard_is_told_on_the_bus(tmp_path: Path) -> None:
    unguarded = PipeWireToolSoundAdapter(guard=str(tmp_path / "missing"))
    bus = Bus(buffer=8)
    async with (
        bus.subscribed(Failed) as failures,
        unguarded.opened({"sink": NAME}, context(bus)) as sound,
    ):
        with anyio.fail_after(PATIENCE):
            assert [chunk async for chunk in sound.heard(Entry.NOTIFICATION)] == []
            failure = await failures.receive()
    assert (failure.problem.category, failure.problem.message) == (
        Category.COULD_NOT_START,
        "the capture of the notification could not start",
    )


async def pid_after_closing(adapter: PipeWireToolSoundAdapter, tmp_path: Path, script: str) -> int:
    section = {"program": program(tmp_path, f"cd {tmp_path}; {script}"), "sink": NAME}
    async with adapter.opened(section, context()) as sound:
        with anyio.fail_after(PATIENCE):
            async with aclosing(sound.heard(Entry.PROGRAMS)) as stream:
                _ = await anext(stream)
    return int((tmp_path / "pid").read_text(encoding="utf-8"))


async def test_the_recorder_ends_when_the_adapter_closes(tmp_path: Path) -> None:
    pid = await pid_after_closing(
        PipeWireToolSoundAdapter(), tmp_path, "echo $$ > pid; printf '\\001\\000'; exec sleep 60"
    )
    assert not is_running(pid)


async def test_a_recorder_that_ignores_the_request_to_end_is_killed(tmp_path: Path) -> None:
    impatient = PipeWireToolSoundAdapter(grace=0.01)
    script = "trap '' TERM; echo $$ > pid; printf '\\001\\000'; while true; do sleep 0.05; done"
    assert not is_running(await pid_after_closing(impatient, tmp_path, script))


def test_the_output_programs_are_pointed_at_is_the_one_the_bridge_creates_for_their_entry() -> None:
    assert PipeWireToolSoundAdapter().output({"sink": "mine"}, Entry.ALARM) == "mine.alarm"


def test_the_output_programs_are_pointed_at_is_the_target_of_their_entry_when_there_is_one() -> None:
    assert PipeWireToolSoundAdapter().output({"targets": EVERY_TARGET}, Entry.ALARM) == "alsa_output.alarm"


def test_every_problem_of_a_section_is_told_with_its_key() -> None:
    problems = PipeWireToolSoundAdapter().problems({"sink": "", "volume": 1})
    assert sorted((problem.detail, problem.category) for problem in problems) == [
        ("sink", Category.COULD_NOT_START),
        ("volume", Category.COULD_NOT_START),
    ]


def test_a_section_with_no_problem_gives_none() -> None:
    assert PipeWireToolSoundAdapter().problems({}) == []


def test_the_schema_is_that_of_its_settings() -> None:
    assert sorted(cast("dict[str, object]", PipeWireToolSoundAdapter().schema["properties"])) == [
        "description",
        "latency",
        "program",
        "sink",
        "targets",
    ]


def which_except(missing: str | None) -> Callable[[str], str | None]:
    def which(name: str) -> str | None:
        return None if name == missing else f"/usr/bin/{name}"

    return which


def test_it_is_available_where_the_recorder_and_its_guard_are_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", which_except(None))
    assert PipeWireToolSoundAdapter().available()


def test_it_is_not_available_where_the_guard_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", which_except("setpriv"))
    assert not PipeWireToolSoundAdapter().available()


def test_it_is_not_available_where_the_recorder_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", which_except("pw-record"))
    assert not PipeWireToolSoundAdapter().available()


async def test_a_recorder_that_holds_the_output_of_the_bridge_is_stopped_and_replaced(tmp_path: Path) -> None:
    orphan = await anyio.open_process(["sleep", "60"])
    proc = tmp_path / "proc"
    (proc / str(orphan.pid)).mkdir(parents=True)
    _ = (proc / str(orphan.pid) / "cmdline").write_bytes(b"\0".join([b"pw-record", b"-P", SINK.encode(), b"-"]) + b"\0")
    adapter = PipeWireToolSoundAdapter(processes=anyio.Path(proc), poll=0.001)
    async with orphan, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(orphan.wait)
        section = {"program": program(tmp_path, "exec sleep 60"), "sink": NAME}
        async with adapter.opened(section, context()):
            assert orphan.returncode is not None


async def test_a_recorder_that_takes_what_an_output_plays_looks_for_no_orphan(tmp_path: Path) -> None:
    bystander = await anyio.open_process(["sleep", "60"])
    proc = tmp_path / "proc"
    (proc / str(bystander.pid)).mkdir(parents=True)
    _ = (proc / str(bystander.pid) / "cmdline").write_bytes(b"\0".join([b"pw-record", b"-P", SINK.encode()]) + b"\0")
    adapter = PipeWireToolSoundAdapter(processes=anyio.Path(proc))
    async with bystander:
        section = {"program": program(tmp_path, "exec sleep 60"), "sink": NAME, "targets": EVERY_TARGET}
        async with adapter.opened(section, context()):
            assert bystander.returncode is None
        bystander.terminate()


HOLDER = """
import sys

import anyio
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus
from aican_tool_sound.entries import Entry
from aican_tool_sound_pipewire.adapter import PipeWireToolSoundAdapter


async def held() -> None:
    context = Context(brick="tool_sound", clock=anyio.current_time, publish=Bus(buffer=8).publish, section=dict)
    async with PipeWireToolSoundAdapter().opened({"program": sys.argv[1], "sink": sys.argv[2]}, context) as sound:
        async for _ in sound.heard(Entry.PROGRAMS):
            pass
        await anyio.sleep_forever()


anyio.run(held)
"""
SETTLED = 2.0
POLL = 0.05


async def is_alive(pid: int) -> bool:
    try:
        stat_line = await anyio.Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError, ProcessLookupError:
        return False
    return stat_line.rsplit(")", 1)[1].split()[0] != "Z"


async def written_pid(path: anyio.Path) -> int:
    for _ in range(round(PATIENCE / POLL)):
        if await path.exists() and (await path.read_text(encoding="utf-8")).strip():
            break
        await anyio.sleep(POLL)
    return int(await path.read_text(encoding="utf-8"))


async def gone_within(pid: int, delay: float) -> bool:
    for _ in range(round(delay / POLL)):
        if not await is_alive(pid):
            return True
        await anyio.sleep(POLL)
    return not await is_alive(pid)


async def recorder_gone_after_the_bridge_ends(tmp_path: Path, number: signal.Signals) -> bool:
    recorder = program(tmp_path, f"cd {tmp_path}; echo $$ > pid; exec sleep 60")
    async with await anyio.open_process([sys.executable, "-c", HOLDER, recorder, NAME]) as bridge:
        pid = await written_pid(anyio.Path(tmp_path / "pid"))
        bridge.send_signal(number)
        _ = await bridge.wait()
    return await gone_within(pid, SETTLED)


@pytest.mark.parametrize("number", [signal.SIGKILL, signal.SIGTERM])
async def test_the_recorder_is_gone_within_two_seconds_however_the_bridge_ends(
    tmp_path: Path, number: signal.Signals
) -> None:
    assert await recorder_gone_after_the_bridge_ends(tmp_path, number)


async def heard_until_cancelled(sound: ToolSound) -> None:
    async for _ in sound.heard(Entry.PROGRAMS):
        pass


async def pid_after_cancelling(tmp_path: Path) -> int:
    section = {"program": program(tmp_path, f"cd {tmp_path}; echo $$ > pid; exec sleep 60"), "sink": NAME}
    with anyio.CancelScope() as scope:
        async with PipeWireToolSoundAdapter().opened(section, context()) as sound, anyio.create_task_group() as tasks:
            _ = tasks.start_soon(heard_until_cancelled, sound)
            _ = await written_pid(anyio.Path(tmp_path / "pid"))
            scope.cancel()
            await anyio.sleep_forever()
    return await written_pid(anyio.Path(tmp_path / "pid"))


async def test_the_recorder_ends_when_the_task_that_holds_the_adapter_is_cancelled(tmp_path: Path) -> None:
    assert not await is_alive(await pid_after_cancelling(tmp_path))
