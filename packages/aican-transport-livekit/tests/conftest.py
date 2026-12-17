import json
import math
import os
import secrets
import socket
import struct
import subprocess
from base64 import urlsafe_b64decode
from collections.abc import AsyncGenerator, Callable, Generator, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Final, Protocol, cast

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_transport.audio import CHANNELS, RATE
from aican_transport_livekit.adapter import LiveKitTransportAdapter
from aican_transport_livekit.domain.admission import Admission
from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.domain.suite import ML_DSA_87
from aican_transport_livekit.implementation.hpke.call_key import Sign
from aican_transport_livekit.implementation.jws.signature import Signer
from aican_transport_livekit.implementation.jwt.token import Minter
from aican_transport_livekit.implementation.rtc.engine import connected
from aican_transport_livekit.implementation.rtc.transport import Connecting, Room, Ticket
from aican_transport_livekit.settings import LiveKitSettings
from anyio.from_thread import start_blocking_portal
from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ec import SECP384R1, EllipticCurvePrivateKey, generate_private_key
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA87PrivateKey
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM1024PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from livekit import rtc
from livekit.rtc.room import EventTypes

PATIENCE: Final = 30.0
POLL: Final = 0.1
HOST: Final = "127.0.0.1"
IMAGE: Final = "livekit/livekit-server:v1.13.11@sha256:25cd902de7cacbd5f1f779f6a6ac1eae20ba8f56b0935934ce6b0ab80d1e3d20"
API_KEY: Final = "aican"
ROOM: Final = "home"
PHONE: Final = "phone"
CALL_KEY: Final = f"aican.call_key.1.{PHONE}"
TONE: Final = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * n / RATE))) for n in range(480))
PHONE_KEYS: Final[tuple[MLKEM1024PrivateKey, EllipticCurvePrivateKey]] = (
    MLKEM1024PrivateKey.generate(),
    generate_private_key(SECP384R1()),
)
BRIDGE_KEY: Final = MLDSA87PrivateKey.generate()
SUITE: Final = hpke.Suite(hpke.KEM.MLKEM1024_P384, hpke.KDF.HKDF_SHA384, hpke.AEAD.AES_256_GCM)


@dataclass(frozen=True, slots=True, kw_only=True)
class Server:
    url: str
    secret: str = field(repr=False)


def phone_public_key() -> bytes:
    return PHONE_KEYS[0].public_key().public_bytes_raw() + PHONE_KEYS[1].public_key().public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )


def free_port(kind: socket.SocketKind) -> int:
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.bind((HOST, 0))
        _, port = cast("tuple[str, int]", probe.getsockname())
        return port


def configuration(port: int) -> str:
    return json.dumps(
        {
            "port": port,
            "bind_addresses": [HOST],
            "rtc": {
                "tcp_port": free_port(socket.SOCK_STREAM),
                "udp_port": free_port(socket.SOCK_DGRAM),
                "node_ip": HOST,
                "use_external_ip": False,
            },
        }
    )


async def polled(port: int) -> None:
    try:
        async with await anyio.connect_tcp(HOST, port):
            return
    except OSError:
        await anyio.sleep(POLL)
    await polled(port)


@asynccontextmanager
async def running_server(directory: Path) -> AsyncGenerator[Server]:
    port = free_port(socket.SOCK_STREAM)
    secret = secrets.token_hex(32)
    name = f"aican-livekit-{secrets.token_hex(4)}"
    command = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "host",
        "--env",
        "LIVEKIT_KEYS",
        IMAGE,
        "--config-body",
        configuration(port),
    ]
    environment = {**os.environ, "LIVEKIT_KEYS": f"{API_KEY}: {secret}"}
    with (directory / "livekit-server.log").open("wb") as log:
        daemon = await anyio.open_process(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=environment
        )
    async with daemon:
        try:
            with anyio.fail_after(PATIENCE):
                await polled(port)
            yield Server(url=f"ws://{HOST}:{port}", secret=secret)
        finally:
            with anyio.CancelScope(shield=True):
                _ = await anyio.run_process(["docker", "rm", "--force", name], check=False)


def unsealed(envelope: str) -> bytes:
    statement = cast("dict[str, object]", json.loads(urlsafe_b64decode(envelope.split(".")[1] + "==")))
    return SUITE.decrypt(
        urlsafe_b64decode(str(statement["key"]) + "=="),
        hpke.MLKEM1024P384PrivateKey(*PHONE_KEYS),
        info=f"aican.call_key 1\n{PHONE}\n{statement['jti']}\n{ROOM}".encode(),
    )


def rekey(room: rtc.Room, participant: rtc.RemoteParticipant) -> None:
    envelope = participant.attributes.get(CALL_KEY)
    if envelope and room.e2ee_manager.key_provider:
        room.e2ee_manager.key_provider.set_shared_key(unsealed(envelope), 0)


def rekey_on_change(room: rtc.Room, _changed: Mapping[str, str], participant: rtc.RemoteParticipant) -> None:
    rekey(room, participant)


class Listening(Protocol):
    def on(self, event: EventTypes, callback: Callable[..., None], /) -> object: ...


def listening(room: rtc.Room) -> Listening:
    return cast("Listening", room)


async def toned(source: rtc.AudioSource) -> None:
    frame = rtc.AudioFrame(TONE, RATE, CHANNELS, len(TONE) // 2)
    while True:
        await source.capture_frame(frame)


@asynccontextmanager
async def speaking(server: Server) -> AsyncGenerator[None]:
    token = Minter(admission=Admission(room=ROOM, identity=PHONE, issuer=API_KEY, lifetime=600), secret=server.secret)
    room = rtc.Room()
    _ = listening(room).on("participant_connected", partial(rekey, room))
    _ = listening(room).on("participant_attributes_changed", partial(rekey_on_change, room))
    options = rtc.RoomOptions(
        encryption=rtc.E2EEOptions(key_provider_options=rtc.KeyProviderOptions(shared_key=secrets.token_bytes(32)))
    )
    await room.connect(server.url, token(), options)
    source = rtc.AudioSource(RATE, CHANNELS)
    track = rtc.LocalAudioTrack.create_audio_track("tone", source)
    _ = await room.local_participant.publish_track(
        track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
    )
    try:
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(toned, source)
            yield
            tasks.cancel_scope.cancel()
    finally:
        with anyio.CancelScope(shield=True):
            await room.disconnect()
            await source.aclose()


def bridge_signer(_settings: LiveKitSettings) -> Sign:
    return Signer(signing={ML_DSA_87: BRIDGE_KEY.sign})


def paired_phone(_settings: LiveKitSettings) -> tuple[Phone, ...]:
    return (Phone(id=PHONE, name="Marc's phone", public_key=phone_public_key(), suites=frozenset({1})),)


def through(server: Server, queue_size_ms: int) -> Connecting:
    def call(ticket: Ticket) -> AbstractAsyncContextManager[Room]:
        return connected(replace(ticket, url=server.url), queue_size_ms=queue_size_ms)

    return call


@asynccontextmanager
async def spoken_to(directory: Path) -> AsyncGenerator[Server]:
    async with running_server(directory) as server, speaking(server):
        yield server


@pytest.fixture
def local_livekit(tmp_path: Path) -> Generator[Server]:
    with start_blocking_portal() as portal, portal.wrap_async_context_manager(spoken_to(tmp_path)) as server:
        yield server


@pytest.fixture
def local_livekit_adapter(local_livekit: Server) -> LiveKitTransportAdapter:
    return LiveKitTransportAdapter(
        phones=paired_phone, signer=bridge_signer, connecting=partial(through, local_livekit)
    )


@pytest.fixture
def local_livekit_section(local_livekit: Server) -> Section:
    return {"url": "wss://livekit.invalid", "api_key": API_KEY, "api_secret": local_livekit.secret, "room": ROOM}
