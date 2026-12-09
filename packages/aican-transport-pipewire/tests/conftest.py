import ctypes
import os
import signal
import subprocess
import tempfile
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from contextlib import AbstractContextManager, asynccontextmanager, contextmanager
from functools import partial
from pathlib import Path
from typing import Final

import anyio
import anyio.to_thread
import pytest
from anyio.abc import Process
from anyio.from_thread import start_blocking_portal

PATIENCE: Final = 10.0
NODE: Final = "adapter.auto-port-config = { mode = dsp monitor = true position = preserve }"
PORTS: Final = "adapter.auto-port-config = { mode = dsp }"

for _library in sorted(Path("/usr/lib").glob("*-linux-gnu/pipewire-0.3/jack/libjack.so.0")):
    _ = ctypes.CDLL(str(_library), mode=ctypes.RTLD_GLOBAL)


def sink(name: str) -> str:
    return (
        f"{{ factory = adapter args = {{ factory.name = support.null-audio-sink node.name = {name} "
        f"node.description = {name} media.class = Audio/Sink object.linger = true "
        f"audio.position = [ MONO ] {NODE} }} }}"
    )


def echo_canceller() -> str:
    named = " ".join(
        f"{side}.props = {{ node.name = {name} node.description = {name} {PORTS} }}"
        for side, name in (
            ("capture", "aican-test-aec-capture"),
            ("source", "aican-test-aec-source"),
            ("sink", "aican-test-aec-sink"),
            ("playback", "aican-test-aec-playback"),
        )
    )
    return (
        "{ name = libpipewire-module-echo-cancel args = { library.name = aec/libspa-aec-webrtc "
        f"audio.rate = 48000 {named} }} }}"
    )


def configuration(directory: Path, rate: int) -> Path:
    path = directory / "pipewire.conf"
    modules = " ".join(
        f"{{ name = libpipewire-module-{module} }}"
        for module in (
            "protocol-native",
            "metadata",
            "spa-node-factory",
            "client-node",
            "adapter",
            "link-factory",
            "access",
        )
    )
    _ = path.write_text(
        "\n".join(
            (
                f"context.properties = {{ core.daemon = true core.name = pipewire-0 default.clock.rate = {rate}",
                f"default.clock.allowed-rates = [ {rate} ] default.clock.quantum = 256 support.dbus = false }}",
                "context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert",
                "support.* = support/libspa-support }",
                f"context.modules = [ {modules} {echo_canceller()} ]",
                "context.objects = [ { factory = spa-node-factory args = { factory.name = support.node.driver",
                "node.name = aican-test-driver node.group = pipewire.dummy priority.driver = 20000 } }",
                "{ factory = metadata args = { metadata.name = default } }",
                f"{sink('aican-test-sink')} ]",
            )
        ),
        encoding="utf-8",
    )
    return path


def _listening(socket: Path) -> None:
    deadline = time.monotonic() + PATIENCE
    while not socket.exists() and time.monotonic() < deadline:
        time.sleep(0.01)


@asynccontextmanager
async def _daemon(directory: Path, rate: int) -> AsyncGenerator[Process]:
    command = ["pipewire", "-c", str(configuration(directory, rate))]
    async with await anyio.open_process(command, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as daemon:
        await anyio.to_thread.run_sync(_listening, directory / "pipewire-0")
        yield daemon
        if daemon.returncode is None:
            daemon.terminate()


def _stop(daemon: Process) -> None:
    if daemon.returncode is None:
        daemon.terminate()


@contextmanager
def running_pipewire(directory: Path, rate: int) -> Generator[Callable[[], None]]:
    with start_blocking_portal() as portal, portal.wrap_async_context_manager(_daemon(directory, rate)) as daemon:

        def stop() -> None:
            portal.call(_stop, daemon)

        yield stop


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> Generator[Path]:
    with tempfile.TemporaryDirectory(prefix="aican-pw-") as directory:
        monkeypatch.setenv("PIPEWIRE_RUNTIME_DIR", directory)
        monkeypatch.setenv("XDG_RUNTIME_DIR", directory)
        yield Path(directory)


@pytest.fixture
def pipewire(runtime: Path) -> Generator[Callable[[], None]]:
    with running_pipewire(runtime, 48_000) as daemon:
        yield daemon


@pytest.fixture
def halting(runtime: Path) -> Generator[tuple[Callable[[], None], Callable[[], None]]]:
    with (
        start_blocking_portal() as portal,
        portal.wrap_async_context_manager(_daemon(runtime, 48_000)) as daemon,
    ):
        yield partial(os.kill, daemon.pid, signal.SIGSTOP), partial(os.kill, daemon.pid, signal.SIGKILL)


@pytest.fixture
def serving(runtime: Path) -> Callable[[int], AbstractContextManager[Callable[[], None]]]:
    return partial(running_pipewire, runtime)


@pytest.fixture
def create() -> Callable[[str], Awaitable[None]]:
    async def created(name: str) -> None:
        node = sink(name)
        properties = node[node.index("args = ") + len("args = ") : -1]
        _ = await anyio.run_process(["pw-cli", "create-node", "adapter", properties])

    return created


@pytest.fixture
def choose() -> Callable[[str, str], Awaitable[None]]:
    async def chosen(kind: str, name: str) -> None:
        value = f'{{ "name": "{name}" }}'
        command = ["pw-metadata", "-n", "default", "0", f"default.audio.{kind}", value, "Spa:String:JSON"]
        _ = await anyio.run_process(command)

    return chosen


@pytest.fixture
def forget() -> Callable[[str], Awaitable[None]]:
    async def forgotten(kind: str) -> None:
        _ = await anyio.run_process(["pw-metadata", "-n", "default", "-d", "0", f"default.audio.{kind}"])

    return forgotten
