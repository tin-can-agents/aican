import logging
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, aclosing, asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest
import stamina
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.audio import BLOCK_BYTES
from aican_transport.capabilities import Capabilities
from aican_transport.received import Frame, Received, Speaker, SpeakerJoined
from aican_transport_livekit.domain import call as domain
from aican_transport_livekit.domain.call import Connected, Decrypted, Entered, Interrupted, Published, Subscribed, Track
from aican_transport_livekit.implementation.rtc.transport import CallLostError, Connecting, LiveKit, Room, Ticket

pytestmark = pytest.mark.anyio

MARC = Speaker(id="phone", name="Marc")
VOICE = Track(id="TR_1", speaker=MARC, audio=True, encrypted=True)
IN_CLEAR = Track(id="TR_2", speaker=MARC, audio=True, encrypted=False)
OPAQUE = "opaque"
TICKET = Ticket(url="wss://livekit.example.org", token=OPAQUE, key=b"key", attributes={})
TEN_MS = b"\x01\x02" * (BLOCK_BYTES // 2)
TWENTY_MS = 2 * BLOCK_BYTES
NOW = 100.0
PATIENCE = 5.0
SOUNDING = (Connected(), Subscribed(track=VOICE), Decrypted(speaker=MARC))


@dataclass
class FakeRoom:
    told: Sequence[domain.Event] = ()
    stays: bool = True
    sound: tuple[bytes, ...] = ()
    queued: float = 0.25
    subscribed: list[str] = field(default_factory=list[str])
    sent: list[bytes] = field(default_factory=list[bytes])
    cleared: int = 0

    async def events(self) -> AsyncIterator[domain.Event]:
        for event in self.told:
            yield event
        if self.stays:
            await anyio.sleep_forever()

    def subscribe(self, track_id: str, /) -> None:
        self.subscribed.append(track_id)

    async def heard(self, _track_id: str, /) -> AsyncGenerator[bytes]:
        for pcm in self.sound:
            await anyio.sleep(0.01)
            yield pcm

    async def send(self, pcm: bytes, /) -> None:
        self.sent.append(pcm)
        await anyio.sleep(0.01)

    def clear(self) -> None:
        self.cleared += 1


@dataclass
class Lived:
    livekit: LiveKit
    events: list[Event]


def now() -> float:
    return NOW


async def given_ticket() -> Ticket:
    await anyio.lowlevel.checkpoint()
    return TICKET


def connecting(*rooms: Room) -> Connecting:
    left = iter(rooms)

    @asynccontextmanager
    async def connection(_ticket: Ticket) -> AsyncGenerator[Room]:
        yield next(left)

    return connection


def refusing(reason: str) -> Connecting:
    @asynccontextmanager
    async def connection(_ticket: Ticket) -> AsyncGenerator[Room]:
        if reason:
            raise CallLostError(reason)
        yield FakeRoom()

    return connection


def lived(connection: Callable[[Ticket], AbstractAsyncContextManager[Room]]) -> Lived:
    events: list[Event] = []

    async def publish(event: Event, /) -> None:
        events.append(event)

    livekit = LiveKit(connecting=connection, tickets=given_ticket, clock=now, publish=publish, brick="transport")
    return Lived(livekit=livekit, events=events)


@asynccontextmanager
async def running(room: FakeRoom) -> AsyncGenerator[Lived]:
    life = lived(connecting(room))
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(life.livekit.run)
        with anyio.fail_after(PATIENCE):
            await anyio.wait_all_tasks_blocked()
            yield life
        tasks.cancel_scope.cancel()


async def told_by(room: FakeRoom) -> list[Event]:
    async with running(room) as life:
        return life.events


async def received_from(room: FakeRoom, count: int, *, within: float = PATIENCE) -> list[Received]:
    life = lived(connecting(room))
    received: list[Received] = []

    async def receive(scope: anyio.CancelScope) -> None:
        async with aclosing(life.livekit.carry(silence)) as carried:
            while len(received) < count:
                received.append(await anext(carried))
        scope.cancel()

    async with anyio.create_task_group() as tasks:
        tasks.cancel_scope.deadline = anyio.current_time() + within
        _ = tasks.start_soon(receive, tasks.cancel_scope)
        await anyio.wait_all_tasks_blocked()
        _ = tasks.start_soon(life.livekit.run)
    return received


async def told_after_every_attempt(connection: Connecting, *, attempts: int) -> list[Event]:
    life = lived(connection)
    with stamina.set_testing(testing=True, attempts=attempts), pytest.raises(CallLostError):
        await life.livekit.run()
    return life.events


def silence(size: int, _due: float, /) -> bytes:
    return bytes(size)


def failed(reason: str) -> Failed:
    return Failed(
        brick="transport",
        problem=Problem(
            category=Category.RECOVERING, message="disconnected from the LiveKit room, reconnecting", detail=reason
        ),
    )


def frames(received: list[Received]) -> list[Frame]:
    return [each for each in received if isinstance(each, Frame)]


def test_a_ticket_shows_neither_its_token_nor_its_key() -> None:
    assert repr(TICKET) == "Ticket(url='wss://livekit.example.org')"


def test_the_transport_names_several_speakers_tells_their_presence_and_trusts_nothing_else() -> None:
    assert lived(connecting()).livekit.capabilities == Capabilities(
        cancels_echo=False,
        exact_timing=False,
        several_speakers=True,
        overlaps=False,
        tells_presence=True,
        carries_text=False,
    )


async def test_a_connection_is_said_on_the_bus() -> None:
    assert await told_by(FakeRoom(told=(Connected(),))) == [Ready(brick="transport")]


async def test_an_interruption_and_its_end_are_said_on_the_bus() -> None:
    told = (Connected(), Interrupted(), Connected())
    assert await told_by(FakeRoom(told=told)) == [
        Ready(brick="transport"),
        failed("interrupted"),
        Ready(brick="transport"),
    ]


async def test_a_call_that_ends_is_said_on_the_bus() -> None:
    room = FakeRoom(told=(Connected(),), stays=False)
    assert await told_after_every_attempt(connecting(room), attempts=1) == [
        Ready(brick="transport"),
        failed("the call ended"),
    ]


async def test_a_call_that_ends_is_made_again() -> None:
    rooms = (FakeRoom(told=(Connected(),), stays=False), FakeRoom(told=(Connected(),), stays=False))
    assert (await told_after_every_attempt(connecting(*rooms), attempts=2)).count(Ready(brick="transport")) == 2


async def test_a_server_that_refuses_again_and_again_is_said_once() -> None:
    assert await told_after_every_attempt(refusing("unreachable"), attempts=3) == [failed("unreachable")]


async def test_a_call_lost_is_no_longer_spoken_to() -> None:
    room = FakeRoom(told=(Connected(),), stays=False)
    life = lived(connecting(room))
    with stamina.set_testing(testing=True, attempts=1), pytest.raises(CallLostError):
        await life.livekit.run()
    assert life.livekit.room is None


async def test_an_encrypted_voice_is_subscribed_to() -> None:
    room = FakeRoom(told=(Connected(), Published(track=VOICE)))
    async with running(room):
        pass
    assert room.subscribed == ["TR_1"]


async def test_a_voice_in_clear_is_never_subscribed_to_and_the_log_says_why(
    caplog: pytest.LogCaptureFixture,
) -> None:
    room = FakeRoom(told=(Connected(), Published(track=IN_CLEAR), Published(track=VOICE)))
    with caplog.at_level(logging.WARNING):
        async with running(room):
            pass
    assert (room.subscribed, caplog.messages) == (
        ["TR_1"],
        ["refused to hear 'Marc', identity phone: its track is not encrypted"],
    )


async def test_the_voice_of_a_speaker_holding_the_key_is_heard() -> None:
    room = FakeRoom(told=SOUNDING, sound=(TEN_MS,))
    assert await received_from(room, 1) == [Frame(pcm=TEN_MS, at=NOW - 0.01, position=0, speaker=MARC)]


async def test_the_positions_count_the_samples_heard() -> None:
    room = FakeRoom(told=SOUNDING, sound=(TEN_MS, TEN_MS, TEN_MS))
    assert [frame.position for frame in frames(await received_from(room, 3))] == [0, 480, 960]


async def test_the_voice_of_a_speaker_without_the_key_is_never_heard() -> None:
    told = (Connected(), Subscribed(track=VOICE), Entered(speaker=MARC))
    room = FakeRoom(told=told, sound=(TEN_MS,) * 5)
    assert await received_from(room, 2, within=0.2) == [SpeakerJoined(speaker=MARC)]


async def test_what_comes_while_nobody_carries_is_dropped() -> None:
    async with running(FakeRoom(told=(Connected(), Entered(speaker=MARC)))) as life:
        assert life.livekit.inbox is None


async def test_the_voice_is_pulled_twenty_milliseconds_at_once_due_after_what_is_queued() -> None:
    pulled: list[tuple[int, float]] = []

    def outgoing(size: int, due: float, /) -> bytes:
        pulled.append((size, due))
        return bytes(size)

    async with running(FakeRoom(told=(Connected(),))) as life, aclosing(life.livekit.carry(outgoing)) as received:
        with anyio.move_on_after(0.05):
            _ = await anext(received)
    assert set(pulled) == {(TWENTY_MS, NOW + 0.25)}


async def test_the_room_sets_the_pace_of_the_voice() -> None:
    room = FakeRoom(told=(Connected(),))
    async with running(room) as life, aclosing(life.livekit.carry(silence)) as received:
        with anyio.move_on_after(0.1):
            _ = await anext(received)
    assert 1 <= len(room.sent) <= 11


async def test_a_voice_that_falls_short_is_completed_with_silence() -> None:
    def outgoing(_size: int, _due: float, /) -> bytes:
        return b"\x01\x01"

    room = FakeRoom(told=(Connected(),))
    async with running(room) as life, aclosing(life.livekit.carry(outgoing)) as received:
        with anyio.move_on_after(0.05):
            _ = await anext(received)
    assert room.sent[0] == b"\x01\x01" + bytes(TWENTY_MS - 2)


async def test_no_voice_is_pulled_while_the_connection_is_interrupted() -> None:
    room = FakeRoom(told=(Connected(), Interrupted()))
    async with running(room) as life, aclosing(life.livekit.carry(silence)) as received:
        with anyio.move_on_after(0.05):
            _ = await anext(received)
    assert room.sent == []


async def test_an_interruption_drops_the_voice_queued() -> None:
    room = FakeRoom(told=(Connected(), Interrupted()))
    async with running(room):
        pass
    assert room.cleared == 1


async def test_a_discard_drops_the_voice_queued() -> None:
    room = FakeRoom(told=(Connected(),))
    async with running(room) as life:
        life.livekit.discard()
    assert room.cleared == 1


async def test_a_discard_outside_a_call_drops_nothing() -> None:
    room = FakeRoom()
    lived(connecting(room)).livekit.discard()
    assert room.cleared == 0


async def test_leaving_the_carry_drops_the_voice_queued() -> None:
    room = FakeRoom(told=(Connected(), Entered(speaker=MARC)))
    _ = await received_from(room, 1)
    assert room.cleared == 1
