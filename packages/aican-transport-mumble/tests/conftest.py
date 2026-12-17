import math
import os
import secrets
import socket
import ssl
import struct
import subprocess
from collections.abc import AsyncGenerator, Generator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, cast

import anyio
import pytest
from aican_kernel.adapter import Section
from anyio.from_thread import start_blocking_portal
from anyio.streams.tls import TLSAttribute
from pymumble_rev import ClientConfig, MumbleClient

PATIENCE: Final = 10.0
POLL: Final = 0.05
HOST: Final = "127.0.0.1"
IMAGE: Final = Path(__file__).parents[3] / "containers" / "mumble-server.Dockerfile"
IMAGE_PORT: Final = 64738
TONE: Final = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * n / 48000))) for n in range(960))


@dataclass(frozen=True, slots=True, kw_only=True)
class Server:
    port: int
    password: str
    certificate: Path


@dataclass(frozen=True, slots=True, kw_only=True)
class Launch:
    command: tuple[str, ...]
    environment: Mapping[str, str]


class Launcher(Protocol):
    async def __call__(self, directory: Path, port: int, password: str, /) -> Launch: ...


class Tone:
    def read(self, size: int) -> bytes:
        return (TONE * (size // len(TONE) + 1))[:size]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        _, port = cast("tuple[str, int]", probe.getsockname())
        return port


def configuration(directory: Path, port: int, password: str) -> Path:
    lines = (
        f"database={directory / 'mumble-server.sqlite'}",
        f"host={HOST}",
        f"port={port}",
        f"serverpassword={password}",
        "bonjour=false",
        'ice=""',
        "users=10",
    )
    path = directory / "mumble-server.ini"
    _ = path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def unverified() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


async def certificate(port: int) -> str:
    async with await anyio.connect_tcp(HOST, port, ssl_context=unverified(), tls_standard_compatible=False) as stream:
        return ssl.DER_cert_to_PEM_cert(cast("bytes", stream.extra_attributes[TLSAttribute.peer_certificate_binary]()))


async def polled(port: int) -> str:
    try:
        return await certificate(port)
    except OSError, anyio.EndOfStream, anyio.BrokenResourceError:
        await anyio.sleep(POLL)
    return await polled(port)


async def local_daemon(directory: Path, port: int, password: str) -> Launch:
    return Launch(
        command=("mumble-server", "-fg", "-ini", str(configuration(directory, port, password))),
        environment={},
    )


def pinned_image() -> str:
    return IMAGE.read_text(encoding="utf-8").removeprefix("FROM ").strip()


def official_image(item: pytest.Item) -> Launcher:
    async def launch(_directory: Path, port: int, password: str) -> Launch:
        image = pinned_image()
        item.add_report_section("setup", "image", image)
        _ = await anyio.run_process(("docker", "pull", "--quiet", image), stdout=None, stderr=None)
        return Launch(
            command=(
                "docker",
                "run",
                "--rm",
                "--pull",
                "never",
                "--publish",
                f"{HOST}:{port}:{IMAGE_PORT}/tcp",
                "--publish",
                f"{HOST}:{port}:{IMAGE_PORT}/udp",
                "--env",
                "MUMBLE_CONFIG_SERVERPASSWORD",
                image,
            ),
            environment={"MUMBLE_CONFIG_SERVERPASSWORD": password},
        )

    return launch


@asynccontextmanager
async def running_server(directory: Path, launcher: Launcher) -> AsyncGenerator[Server]:
    port = free_port()
    password = secrets.token_hex(8)
    launch = await launcher(directory, port, password)
    with (directory / "mumble-server.log").open("wb") as log:
        daemon = await anyio.open_process(
            launch.command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env={**os.environ, **launch.environment},
        )
    async with daemon:
        try:
            with anyio.fail_after(PATIENCE):
                served = await polled(port)
            pinned = directory / "server.pem"
            _ = pinned.write_text(served, encoding="utf-8")
            yield Server(port=port, password=password, certificate=pinned)
        finally:
            daemon.terminate()


@asynccontextmanager
async def speaking(server: Server, name: str) -> AsyncGenerator[None]:
    context = ssl.create_default_context(cafile=str(server.certificate))
    context.check_hostname = False
    config = ClientConfig(username=name, password=server.password, client_type="bot")
    async with MumbleClient(HOST, config, port=server.port, ssl_context=context) as client:
        _ = client.play(Tone())
        yield


@asynccontextmanager
async def spoken_to(directory: Path, launcher: Launcher) -> AsyncGenerator[Server]:
    async with running_server(directory, launcher) as server, speaking(server, "marc"):
        yield server


def sections(directory: Path, launcher: Launcher) -> Generator[Section]:
    with start_blocking_portal() as portal, portal.wrap_async_context_manager(spoken_to(directory, launcher)) as server:
        yield {
            "host": HOST,
            "port": server.port,
            "password": server.password,
            "username": "claude",
            "server_certificate": str(server.certificate),
        }


@pytest.fixture
def local_mumble_section(tmp_path: Path) -> Generator[Section]:
    yield from sections(tmp_path, local_daemon)


@pytest.fixture
def official_mumble_section(tmp_path: Path, request: pytest.FixtureRequest) -> Generator[Section]:
    yield from sections(tmp_path, official_image(cast("pytest.Item", request.node)))
