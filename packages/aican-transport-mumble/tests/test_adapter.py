from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_kernel.problems import Category
from aican_testing.conformance import AdapterConformance, Settled, said_its_first_word
from aican_testing.transport_conformance import TransportConformance, context
from aican_transport_mumble.adapter import MumbleTransportAdapter
from aican_transport_mumble.implementation.mumble.connection import Access
from aican_transport_mumble.implementation.mumble.transport import Client, Mumble
from pymumble_rev import ServerState, User, events, opus
from pymumble_rev.audio import AudioSource

pytestmark = pytest.mark.anyio

SECTION: Final[Section] = {
    "host": "voice.example.org",
    "port": 64739,
    "password": "secret",
    "username": "claude",
    "server_certificate": "/etc/aican/server.pem",
}
SPEAKER = User(session=1, name="marc", cert_hash="6f0b58787b96ff978ba512c74a1c3ca4aabab441")
BRIDGE = User(session=3, name="claude")
TWENTY_MS = bytes(1920)
PACE = 0.002
ANSWER = "Read you."


@dataclass
class EndlessClient:
    state: ServerState = field(default_factory=lambda: ServerState(session=3, users={1: SPEAKER, 3: BRIDGE}))
    close_reason: str | None = None
    playing: list[AudioSource] = field(default_factory=list[AudioSource])
    answers: list[events.TextMessage] = field(default_factory=list[events.TextMessage])

    async def events(self) -> AsyncIterator[events.Event]:
        encoder = opus.Encoder(channels=1)
        number = 0
        while True:
            for source in self.playing:
                _ = source.read(len(TWENTY_MS))
            while self.answers:
                yield self.answers.pop(0)
            yield events.AudioReceived(
                sender_session=1,
                frame_number=number,
                opus_data=encoder.encode(TWENTY_MS),
                context=0,
                is_terminator=False,
                volume_adjustment=1.0,
            )
            number += 2
            await anyio.sleep(PACE)

    def play(self, source: AudioSource, /) -> None:
        self.playing.append(source)

    async def send_text(self, _message: str, /, *, channel_ids: Iterable[int]) -> None:
        self.answers.append(
            events.TextMessage(
                actor=SPEAKER.session, message=ANSWER, sessions=(), channel_ids=tuple(channel_ids), tree_ids=()
            )
        )


async def endless_connection(_access: Access, session: Callable[[Client], Awaitable[None]]) -> None:
    await session(EndlessClient())


class TestTheMumbleTransportConforms(TransportConformance, AdapterConformance):
    @pytest.fixture
    def transport_adapter(self) -> MumbleTransportAdapter:
        return MumbleTransportAdapter(connecting=endless_connection)

    @pytest.fixture
    def transport_section(self) -> Section:
        return SECTION

    @pytest.fixture
    def adapter(self, transport_adapter: MumbleTransportAdapter) -> MumbleTransportAdapter:
        return transport_adapter

    @pytest.fixture
    def section(self, transport_section: Section) -> Section:
        return transport_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_its_first_word

    @pytest.fixture
    def transport_message(self) -> str:
        return ANSWER


class TestTheMumbleTransportConformsOnALocalServer(TransportConformance):
    @pytest.fixture
    def transport_adapter(self) -> MumbleTransportAdapter:
        return MumbleTransportAdapter()

    @pytest.fixture
    def transport_section(self, local_mumble_section: Section) -> Section:
        return local_mumble_section

    @pytest.fixture
    def transport_message(self, local_mumble_answer: str) -> str:
        return local_mumble_answer


def test_the_settings_given_raise_no_problem() -> None:
    assert MumbleTransportAdapter().problems(SECTION) == []


def test_a_missing_setting_is_a_problem_that_could_not_start() -> None:
    assert [problem.category for problem in MumbleTransportAdapter().problems({"host": "voice.example.org"})] == [
        Category.COULD_NOT_START,
        Category.COULD_NOT_START,
    ]


def test_a_problem_says_which_setting_is_wrong_and_never_its_value() -> None:
    problems = MumbleTransportAdapter().problems({**SECTION, "password": 12})
    assert [(problem.detail, "12" in problem.message) for problem in problems] == [("password", False)]


def test_the_adapter_runs_where_libopus_is_installed() -> None:
    assert MumbleTransportAdapter().available()


def test_every_setting_is_described() -> None:
    properties = cast("dict[str, dict[str, str]]", MumbleTransportAdapter().schema["properties"])
    assert all(each["description"] for each in properties.values())


async def test_the_transport_opened_carries_the_voice_with_the_settings_given() -> None:
    accesses: list[Access] = []
    connected = anyio.Event()

    async def connection(access: Access, session: Callable[[Client], Awaitable[None]]) -> None:
        accesses.append(access)
        connected.set()
        await session(EndlessClient())

    async with MumbleTransportAdapter(connecting=connection).opened(SECTION, context()) as transport:
        await connected.wait()
        assert isinstance(transport, Mumble)
    assert [
        (access.host, access.port, access.username, access.password, access.server_certificate) for access in accesses
    ] == [("voice.example.org", 64739, "claude", SECTION["password"], Path("/etc/aican/server.pem"))]
