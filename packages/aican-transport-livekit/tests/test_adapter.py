import json
import time
from base64 import urlsafe_b64decode
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final, cast

import anyio
import jwt
import pytest
from aican_kernel.adapter import Context, Section
from aican_kernel.events import Event, Failed
from aican_kernel.problems import Category, Problem
from aican_testing.conformance import AdapterConformance, Settled, said_its_first_word
from aican_testing.transport_conformance import TransportConformance, context
from aican_transport.audio import BLOCK_BYTES
from aican_transport.discovery import transport_adapter
from aican_transport.received import Speaker
from aican_transport_livekit.adapter import LiveKitTransportAdapter, UnencryptedCallError
from aican_transport_livekit.domain.call import Connected, Decrypted, Subscribed, Track
from aican_transport_livekit.domain.call import Event as RoomEvent
from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.implementation.disk.phones import PhonesFile
from aican_transport_livekit.implementation.disk.signing_key import signing_key
from aican_transport_livekit.implementation.hpke.call_key import Sign
from aican_transport_livekit.implementation.jws.signature import Signer
from aican_transport_livekit.implementation.rtc.transport import Connecting, Room, Ticket
from aican_transport_livekit.settings import LiveKitSettings
from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ec import SECP384R1, generate_private_key
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA87PrivateKey
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM1024PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

OPAQUE: Final = "0123456789abcdef0123456789abcdef"
SECTION: Final[Section] = {
    "url": "wss://livekit.example.org",
    "api_key": "aican",
    "api_secret": OPAQUE,
    "room": "home",
    "queue_size_ms": 40,
}
BRIDGE: Final = MLDSA87PrivateKey.generate()
RECIPIENT: Final = (MLKEM1024PrivateKey.generate(), generate_private_key(SECP384R1()))
MARC: Final = Speaker(id="phone", name="Marc")
NO_KEY: Final = Problem(
    category=Category.COULD_NOT_START,
    message="no phone is paired, so the call could not be encrypted and the bridge refuses to carry it in clear",
    detail="",
)


class EndlessRoom:
    queued: float = 0.0

    async def events(self) -> AsyncIterator[RoomEvent]:
        yield Connected()
        yield Subscribed(track=Track(id="TR_1", speaker=MARC, audio=True, encrypted=True))
        yield Decrypted(speaker=MARC)
        await anyio.sleep_forever()

    def subscribe(self, _track_id: str, /) -> None:
        return None

    async def heard(self, _track_id: str, /) -> AsyncGenerator[bytes]:
        while True:
            await anyio.sleep(0.002)
            yield bytes(BLOCK_BYTES)

    async def send(self, _pcm: bytes, /) -> None:
        await anyio.sleep(0.002)

    def clear(self) -> None:
        return None


@asynccontextmanager
async def endless_call(_ticket: Ticket) -> AsyncGenerator[Room]:
    yield EndlessRoom()


def endless(_queue_size_ms: int) -> Connecting:
    return endless_call


def public_key() -> bytes:
    return RECIPIENT[0].public_key().public_bytes_raw() + RECIPIENT[1].public_key().public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )


def paired(_settings: LiveKitSettings) -> tuple[Phone, ...]:
    return paired_phones()


def paired_phones() -> tuple[Phone, ...]:
    return (Phone(id="phone", name="Marc's phone", public_key=public_key(), suites=frozenset({1})),)


def nobody(_settings: LiveKitSettings) -> tuple[Phone, ...]:
    return ()


def signer(_settings: LiveKitSettings) -> Sign:
    return Signer(signing={"ML-DSA-87": BRIDGE.sign})


def with_a_phone_paired() -> LiveKitTransportAdapter:
    return LiveKitTransportAdapter(phones=paired, signer=signer, connecting=endless)


class TestTheLiveKitTransportConforms(TransportConformance, AdapterConformance):
    @pytest.fixture
    def transport_adapter(self) -> LiveKitTransportAdapter:
        return with_a_phone_paired()

    @pytest.fixture
    def transport_section(self) -> Section:
        return SECTION

    @pytest.fixture
    def adapter(self, transport_adapter: LiveKitTransportAdapter) -> LiveKitTransportAdapter:
        return transport_adapter

    @pytest.fixture
    def section(self) -> Section:
        return SECTION

    @pytest.fixture
    def settled(self) -> Settled:
        return said_its_first_word


def test_the_adapter_is_found_by_the_name_livekit_in_its_group() -> None:
    assert isinstance(transport_adapter("livekit"), LiveKitTransportAdapter)


def test_the_adapter_can_always_run() -> None:
    assert LiveKitTransportAdapter().available()


def test_the_schema_is_the_one_of_its_own_settings() -> None:
    assert sorted(cast("dict[str, object]", LiveKitTransportAdapter().schema["properties"])) == [
        "api_key",
        "api_secret",
        "identity",
        "listened",
        "phones",
        "queue_size_ms",
        "reference_delay",
        "room",
        "signing_key",
        "url",
    ]


def test_a_wrong_setting_is_a_problem_that_names_it() -> None:
    problems = with_a_phone_paired().problems({**SECTION, "url": "ws://livekit.example.org"})
    assert [(problem.category, problem.detail) for problem in problems] == [(Category.COULD_NOT_START, "url")]


def test_the_settings_are_right_before_a_phone_is_paired() -> None:
    assert LiveKitTransportAdapter().problems(SECTION) == []


@pytest.mark.anyio
async def test_a_call_no_phone_holds_a_key_for_is_never_carried() -> None:
    events: list[Event] = []

    async def publish(event: Event, /) -> None:
        events.append(event)

    told = Context(brick="transport", clock=context().clock, publish=publish)
    with pytest.raises(UnencryptedCallError):
        async with LiveKitTransportAdapter(phones=nobody, connecting=endless).opened(SECTION, told):
            pass
    assert events == [Failed(brick="transport", problem=NO_KEY)]


@pytest.mark.anyio
async def test_the_queue_of_the_call_lasts_what_the_settings_say() -> None:
    queues: list[int] = []

    def noting(queue_size_ms: int) -> Connecting:
        queues.append(queue_size_ms)
        return endless_call

    async with LiveKitTransportAdapter(phones=paired, signer=signer, connecting=noting).opened(SECTION, context()):
        pass
    assert queues == [40]


def test_the_call_is_livekits_own() -> None:
    assert callable(LiveKitTransportAdapter().connecting(60))


def recording(tickets: list[Ticket], made: anyio.Event | None = None) -> LiveKitTransportAdapter:
    @asynccontextmanager
    async def call(ticket: Ticket) -> AsyncGenerator[Room]:
        tickets.append(ticket)
        (made or anyio.Event()).set()
        yield EndlessRoom()

    return LiveKitTransportAdapter(phones=paired, signer=signer, connecting=lambda _queue_size_ms: call)


async def tickets_of_calls(count: int) -> list[Ticket]:
    tickets: list[Ticket] = []
    for _ in range(count):
        made = anyio.Event()
        async with recording(tickets, made).opened(SECTION, context()):
            await made.wait()
    return tickets


def stated(envelope: str) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(urlsafe_b64decode(envelope.split(".")[1] + "==")))


@pytest.mark.anyio
async def test_the_key_of_a_call_is_sealed_for_the_phone_paired() -> None:
    ticket = (await tickets_of_calls(1))[0]
    statement = stated(ticket.attributes["aican.call_key.1.phone"])
    suite = hpke.Suite(hpke.KEM.MLKEM1024_P384, hpke.KDF.HKDF_SHA384, hpke.AEAD.AES_256_GCM)
    unsealed = suite.decrypt(
        urlsafe_b64decode(str(statement["key"]) + "=="),
        hpke.MLKEM1024P384PrivateKey(*RECIPIENT),
        info=f"aican.call_key 1\nphone\n{statement['jti']}\nhome".encode(),
    )
    assert unsealed == ticket.key


@pytest.mark.anyio
async def test_the_envelope_of_a_phone_is_signed_by_the_bridge() -> None:
    envelope = (await tickets_of_calls(1))[0].attributes["aican.call_key.1.phone"]
    signed, _, signature = envelope.rpartition(".")
    BRIDGE.public_key().verify(urlsafe_b64decode(signature + "=="), signed.encode())


@pytest.mark.anyio
async def test_the_envelope_of_a_phone_says_when_the_bridge_joined() -> None:
    before = int(time.time())
    envelope = (await tickets_of_calls(1))[0].attributes["aican.call_key.1.phone"]
    assert before <= cast("int", stated(envelope)["iat"]) <= time.time()


def test_the_key_that_signs_is_the_one_of_the_file_of_the_settings(tmp_path: Path) -> None:
    path = tmp_path / "bridge-key.pem"
    sign = LiveKitTransportAdapter().signer(LiveKitSettings.model_validate({**SECTION, "signing_key": path}))
    signed, _, signature = sign("ML-DSA-87", {"aud": "phone"}).rpartition(".")
    signing_key(path).public_key().verify(urlsafe_b64decode(signature + "=="), signed.encode())


@pytest.mark.anyio
async def test_each_call_has_a_key_of_its_own() -> None:
    assert len({ticket.key for ticket in await tickets_of_calls(2)}) == 2


@pytest.mark.anyio
async def test_the_token_of_a_call_opens_one_room_to_the_bridge_for_five_minutes() -> None:
    ticket = (await tickets_of_calls(1))[0]
    claims = cast("dict[str, object]", jwt.decode(ticket.token, OPAQUE, algorithms=["HS256"]))
    assert (claims["iss"], claims["sub"], cast("int", claims["exp"]) - cast("int", claims["nbf"])) == (
        "aican",
        "aican",
        300,
    )


@pytest.mark.anyio
async def test_the_phones_paired_are_those_of_the_file_of_the_settings(tmp_path: Path) -> None:
    path = tmp_path / "phones.json"
    phone = Phone(id="3f2a", name="Marc's phone", public_key=b"public", suites=frozenset({1}))
    PhonesFile(path).save((phone,))
    settings = LiveKitSettings.model_validate({**SECTION, "phones": path})
    assert LiveKitTransportAdapter().phones(settings) == (phone,)


@pytest.mark.anyio
async def test_the_call_of_a_phone_revoked_since_is_never_made() -> None:
    calls: list[Ticket] = []
    told = anyio.Event()
    left = iter((paired_phones(), ()))

    async def publish(_event: Event, /) -> None:
        await anyio.lowlevel.checkpoint()
        told.set()

    def revoked_since(_settings: LiveKitSettings) -> tuple[Phone, ...]:
        return next(left, ())

    adapter = LiveKitTransportAdapter(phones=revoked_since, signer=signer, connecting=recording(calls).connecting)
    async with adapter.opened(SECTION, Context(brick="transport", clock=context().clock, publish=publish)):
        await told.wait()
    assert calls == []


@pytest.mark.integration
class TestTheLiveKitTransportConformsOnALocalServer(TransportConformance):
    @pytest.fixture
    def transport_adapter(self, local_livekit_adapter: LiveKitTransportAdapter) -> LiveKitTransportAdapter:
        return local_livekit_adapter

    @pytest.fixture
    def transport_section(self, local_livekit_section: Section) -> Section:
        return local_livekit_section
