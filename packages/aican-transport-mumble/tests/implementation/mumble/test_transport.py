from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from typing import override

import anyio
import pytest
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.capabilities import NO_CAPABILITIES
from aican_transport.received import (
    Frame,
    Received,
    Speaker,
    SpeakerJoined,
    SpeakerLeft,
    Stalled,
    TransmissionEnded,
    Written,
)
from aican_transport_mumble.implementation.mumble.transport import Client, Counted, Mumble, Presence, pump, speaker_of
from pymumble_rev import MumbleError, ServerState, User, events, opus
from pymumble_rev.audio import AudioSource

pytestmark = pytest.mark.anyio

SPEAKER_HASH = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
USERS = {
    1: User(session=1, name="marc", cert_hash=SPEAKER_HASH),
    2: User(session=2, name="marc", cert_hash="someone else"),
    3: User(session=3, name="claude"),
    4: User(session=4, name="guest"),
}
ELSEWHERE = User(session=1, name="marc", cert_hash=SPEAKER_HASH, channel_id=4)
MARC = Speaker(id=SPEAKER_HASH, name="marc")
TWENTY_MS = bytes(1920)
PATIENCE = 5.0
GONE = "the connection is gone"
READY = Ready(brick="transport")
FAILED = Failed(
    brick="transport",
    problem=Problem(
        category=Category.RECOVERING,
        message="disconnected from the Mumble server, reconnecting",
        detail="server shut down",
    ),
)


def audio_from(session: int, frame_number: int, *, last: bool = False) -> events.AudioReceived:
    return events.AudioReceived(
        sender_session=session,
        frame_number=frame_number,
        opus_data=opus.Encoder(channels=1).encode(TWENTY_MS),
        context=0,
        is_terminator=last,
        volume_adjustment=1.0,
    )


@dataclass
class FakeClient:
    received: tuple[events.Event, ...] = ()
    state: ServerState = field(default_factory=lambda: ServerState(session=3, users=USERS))
    close_reason: str | None = "server shut down"
    playing: list[AudioSource] = field(default_factory=list[AudioSource])
    written: list[tuple[str, tuple[int, ...]]] = field(default_factory=list[tuple[str, tuple[int, ...]]])
    staying: anyio.Event | None = None

    async def events(self) -> AsyncIterator[events.Event]:
        for event in self.received:
            yield event
        if self.staying is not None:
            await self.staying.wait()

    def play(self, source: AudioSource, /) -> None:
        self.playing.append(source)

    async def send_text(self, message: str, /, *, channel_ids: Iterable[int]) -> None:
        if self.close_reason == GONE:
            raise MumbleError(GONE)
        self.written.append((message, tuple(channel_ids)))


@dataclass
class ChangingClient(FakeClient):
    told: tuple[tuple[events.Event, ServerState], ...] = ()

    @override
    async def events(self) -> AsyncIterator[events.Event]:
        for event, state in self.told:
            self.state: ServerState = state
            yield event


def clocked(*arrivals: float) -> Callable[[], float]:
    return iter(arrivals).__next__


def steady() -> float:
    return 42.0


async def pumped(*received: events.Event, clock: Callable[[], float] = steady) -> list[Received]:
    carried: list[Received] = []
    await pump(FakeClient(received=received), carried.append, clock, Counted(), Presence())
    return [each for each in carried if not isinstance(each, SpeakerJoined)]


async def frames_of(*received: events.Event, clock: Callable[[], float] = steady) -> list[Frame]:
    return [each for each in await pumped(*received, clock=clock) if isinstance(each, Frame)]


async def stalls_of(*received: events.Event, arrivals: tuple[float, ...]) -> list[Received]:
    return [each for each in await pumped(*received, clock=clocked(*arrivals)) if isinstance(each, Stalled)]


def test_a_user_is_known_by_the_hash_of_their_certificate() -> None:
    assert speaker_of(USERS[1]) == MARC


def test_a_user_without_certificate_is_known_by_their_session() -> None:
    assert speaker_of(USERS[4]) == Speaker(id="session 4", name="guest")


async def test_the_audio_of_a_user_is_decoded_to_twenty_milliseconds_of_pcm() -> None:
    assert len((await frames_of(audio_from(1, 0)))[0].pcm) == len(TWENTY_MS)


async def test_a_frame_names_its_speaker() -> None:
    assert (await frames_of(audio_from(1, 0)))[0].speaker == MARC


async def test_the_audio_of_several_users_is_carried() -> None:
    assert [frame.speaker.id for frame in await frames_of(audio_from(1, 0), audio_from(2, 0))] == [
        SPEAKER_HASH,
        "someone else",
    ]


async def test_a_frame_is_stamped_with_the_time_it_arrived() -> None:
    assert (await frames_of(audio_from(1, 0)))[0].at == 42.0


async def test_the_audio_of_an_unknown_session_is_ignored() -> None:
    assert await pumped(audio_from(9, 0)) == []


async def test_the_positions_count_the_samples_carried() -> None:
    assert [frame.position for frame in await frames_of(audio_from(1, 0), audio_from(1, 2), audio_from(1, 4))] == [
        0,
        960,
        1920,
    ]


async def test_the_positions_count_the_samples_of_the_frames_skipped() -> None:
    assert [frame.position for frame in await frames_of(audio_from(1, 0), audio_from(1, 8))] == [0, 960 + 6 * 480]


async def test_the_positions_go_on_from_one_transmission_to_the_next() -> None:
    assert [frame.position for frame in await frames_of(audio_from(1, 0, last=True), audio_from(1, 0))] == [0, 960]


async def test_the_end_of_a_transmission_is_carried_after_its_last_frame() -> None:
    assert [type(each) for each in await pumped(audio_from(1, 0, last=True))] == [Frame, TransmissionEnded]


async def test_the_end_of_a_transmission_names_its_speaker() -> None:
    assert (await pumped(audio_from(1, 0, last=True)))[-1] == TransmissionEnded(speaker=MARC)


async def test_a_frame_in_the_middle_of_a_transmission_does_not_end_it() -> None:
    assert [type(each) for each in await pumped(audio_from(1, 0))] == [Frame]


async def test_a_stall_is_carried_with_its_wait() -> None:
    assert await stalls_of(audio_from(1, 0), audio_from(1, 2), arrivals=(1.0, 1.5)) == [Stalled(waited=0.5)]


async def test_frames_on_time_carry_no_stall() -> None:
    assert await stalls_of(audio_from(1, 0), audio_from(1, 1), arrivals=(1.0, 1.02)) == []


async def test_the_stall_comes_before_the_frame_that_ended_it() -> None:
    assert [type(each) for each in await pumped(audio_from(1, 0), audio_from(1, 2), clock=clocked(1.0, 1.5))] == [
        Frame,
        Stalled,
        Frame,
    ]


async def test_a_stalled_frame_still_comes_through() -> None:
    assert len(await frames_of(audio_from(1, 0), audio_from(1, 2), clock=clocked(1.0, 1.5))) == 2


async def test_the_speaker_can_talk_again_after_a_pause() -> None:
    assert len(await frames_of(audio_from(1, 0, last=True), audio_from(1, 1))) == 2


async def test_a_user_who_left_has_no_stall_when_they_come_back() -> None:
    left = events.UserLeft(user=USERS[1], actor=None, reason="", ban=False)
    assert await stalls_of(audio_from(1, 0), left, audio_from(1, 0), arrivals=(1.0, 5.0)) == []


async def test_the_audio_that_follows_a_stall_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(
        audio_from(1, 0), audio_from(1, 2), audio_from(1, 4), audio_from(1, 6), clock=clocked(1.0, 1.5, 1.5, 1.9)
    )
    assert "after the stall, 0.04 s of audio arrived within 200 ms (0.2x real time)" in caplog.text


async def test_a_new_stall_logs_the_recovery_of_the_previous_one(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(audio_from(1, 0), audio_from(1, 2), audio_from(1, 4), clock=clocked(1.0, 1.5, 1.65))
    assert "after the stall, 0.02 s of audio arrived within 200 ms (0.1x real time)" in caplog.text


async def test_a_stall_is_logged_with_the_frames_skipped(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(audio_from(1, 0), audio_from(1, 8), clock=clocked(1.0, 1.5))
    assert "audio stalled 500 ms before frame 8, 6 frames skipped" in caplog.text


def written_by(
    actor: int | None, message: str, *, channel_ids: tuple[int, ...] = (0,), sessions: tuple[int, ...] = ()
) -> events.TextMessage:
    return events.TextMessage(actor=actor, message=message, sessions=sessions, channel_ids=channel_ids, tree_ids=())


async def test_a_message_written_in_the_channel_of_the_bridge_is_carried_with_its_writer() -> None:
    assert await pumped(written_by(1, "Hello.")) == [Written(speaker=MARC, text="Hello.")]


async def test_a_message_is_carried_in_order_with_the_voice() -> None:
    assert [type(each) for each in await pumped(audio_from(1, 0), written_by(1, "Hello."), audio_from(1, 1))] == [
        Frame,
        Written,
        Frame,
    ]


async def test_a_message_written_in_another_channel_is_not_carried() -> None:
    assert await pumped(written_by(1, "Hello.", channel_ids=(4,))) == []


async def test_a_private_message_to_the_bridge_is_not_carried() -> None:
    assert await pumped(written_by(1, "Hello.", channel_ids=(), sessions=(3,))) == []


async def test_a_message_of_the_server_itself_is_not_carried() -> None:
    assert await pumped(written_by(None, "Welcome.")) == []


async def test_a_message_of_an_unknown_session_is_not_carried() -> None:
    assert await pumped(written_by(9, "Hello.")) == []


async def test_no_message_is_carried_before_the_server_says_who_the_bridge_is() -> None:
    carried: list[Received] = []
    await pump(
        FakeClient(received=(written_by(1, "Hello."),), state=ServerState(users=USERS)),
        carried.append,
        steady,
        Counted(),
        Presence(),
    )
    assert carried == []


async def test_a_message_is_carried_as_the_plain_text_its_html_shows() -> None:
    told = written_by(1, "It&#39;s &lt;b&gt; &amp; <b>down</b>.<br />Up <a href='https://example.org'>here</a>.")
    assert await pumped(told) == [Written(speaker=MARC, text="It's <b> & down.\nUp here.")]


def in_the_channel(*sessions: int) -> ServerState:
    return ServerState(session=3, users={session: USERS[session] for session in (3, *sessions)})


def left(session: int) -> events.UserLeft:
    return events.UserLeft(user=USERS[session], actor=None, reason="", ban=False)


async def presence_told(*told: tuple[events.Event, ServerState], started: ServerState) -> list[Received]:
    carried: list[Received] = []
    await pump(ChangingClient(told=told, state=started), carried.append, steady, Counted(), Presence())
    return carried


async def test_a_user_there_before_the_bridge_is_carried_as_joining() -> None:
    assert await presence_told(started=in_the_channel(1)) == [SpeakerJoined(speaker=MARC)]


async def test_a_user_joining_is_carried() -> None:
    joined = (events.UserJoined(user=USERS[1]), in_the_channel(1))
    assert await presence_told(joined, started=in_the_channel()) == [SpeakerJoined(speaker=MARC)]


async def test_a_user_joining_another_channel_is_not_carried() -> None:
    elsewhere = ServerState(session=3, users={3: USERS[3], 1: ELSEWHERE})
    assert await presence_told((events.UserJoined(user=ELSEWHERE), elsewhere), started=in_the_channel()) == []


async def test_a_user_moving_into_the_channel_is_carried_as_joining() -> None:
    elsewhere = ServerState(session=3, users={3: USERS[3], 1: ELSEWHERE})
    moved = events.UserUpdated(user=USERS[1], previous=ELSEWHERE, changed=frozenset({"channel_id"}), actor=None)
    assert await presence_told((moved, in_the_channel(1)), started=elsewhere) == [SpeakerJoined(speaker=MARC)]


async def test_a_user_leaving_is_carried() -> None:
    told = await presence_told((left(1), in_the_channel()), started=in_the_channel(1))
    assert told == [SpeakerJoined(speaker=MARC), SpeakerLeft(speaker=MARC)]


async def test_a_user_still_there_after_a_reconnection_is_not_carried_again() -> None:
    clients = (FakeClient(state=in_the_channel(1)), FakeClient(state=in_the_channel(1)))
    assert await heard_while_carrying(mumble_over(*clients)) == [SpeakerJoined(speaker=MARC)]


async def test_a_user_gone_at_a_reconnection_is_carried_as_leaving() -> None:
    clients = (FakeClient(state=in_the_channel(1)), FakeClient(state=in_the_channel()))
    assert await heard_while_carrying(mumble_over(*clients)) == [
        SpeakerJoined(speaker=MARC),
        SpeakerLeft(speaker=MARC),
    ]


async def test_a_user_there_before_the_carrying_is_carried_as_joining() -> None:
    mumble = mumble_over(FakeClient(state=in_the_channel(1), staying=anyio.Event()))
    items: list[Received] = []
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(mumble.run)
        await anyio.wait_all_tasks_blocked()
        async with carrying(mumble) as carried:
            await anyio.wait_all_tasks_blocked()
            items.extend(carried)
        tasks.cancel_scope.cancel()
    assert items == [SpeakerJoined(speaker=MARC)]


async def test_a_user_joining_is_logged_with_their_session(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(events.UserJoined(user=USERS[4]))
    assert "'guest' joined, session 4" in caplog.text


async def test_a_user_leaving_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(events.UserLeft(user=USERS[1], actor=None, reason="", ban=False))
    assert "'marc' left, session 1" in caplog.text


async def test_a_user_removed_by_another_is_logged_with_who_and_why(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(events.UserLeft(user=USERS[2], actor=3, reason="spam", ban=True))
    assert "'marc' left, session 2, banned by session 3: 'spam'" in caplog.text


async def test_a_user_kicked_by_another_is_logged_as_kicked(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await pumped(events.UserLeft(user=USERS[2], actor=3, reason="", ban=False))
    assert "'marc' left, session 2, kicked by session 3: ''" in caplog.text


async def test_a_user_moving_to_another_channel_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    moved = User(session=1, name="marc", cert_hash=SPEAKER_HASH, channel_id=4)
    _ = await pumped(events.UserUpdated(user=moved, previous=USERS[1], changed=frozenset({"channel_id"}), actor=None))
    assert "'marc' moved to channel 4, session 1" in caplog.text


async def test_other_user_changes_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    muted = User(session=1, name="marc", cert_hash=SPEAKER_HASH, self_mute=True)
    _ = await pumped(events.UserUpdated(user=muted, previous=USERS[1], changed=frozenset({"self_mute"}), actor=None))
    assert caplog.text == ""


@dataclass
class Told:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


def connections_to(*clients: FakeClient) -> Callable[[Callable[[Client], Awaitable[None]]], Awaitable[None]]:
    async def connection(session: Callable[[Client], Awaitable[None]]) -> None:
        for client in clients:
            await session(client)

    return connection


def mumble_over(*clients: FakeClient, told: Told | None = None) -> Mumble:
    return Mumble(connection=connections_to(*clients), clock=steady, publish=told or Told(), brick="transport")


def outgoing_audio(size: int, due: float, /) -> bytes:
    return bytes([int(due)]) * size


@asynccontextmanager
async def carrying(mumble: Mumble) -> AsyncGenerator[list[Received]]:
    items: list[Received] = []

    async def collect() -> None:
        received = mumble.carry(outgoing_audio)
        while True:
            items.append(await anext(received))

    with anyio.fail_after(PATIENCE):
        async with anyio.create_task_group() as tasks:
            _ = tasks.start_soon(collect)
            await anyio.wait_all_tasks_blocked()
            yield items
            tasks.cancel_scope.cancel()


async def heard_while_carrying(mumble: Mumble) -> list[Received]:
    async with carrying(mumble) as items:
        await mumble.run()
        await anyio.wait_all_tasks_blocked()
        return list(items)


def sent(clients: tuple[FakeClient, ...]) -> list[bytes | None]:
    return [source.read(len(TWENTY_MS)) for client in clients for source in client.playing]


def test_the_transport_trusts_no_capability_but_tells_who_speaks_who_is_there_and_what_is_written() -> None:
    assert mumble_over().capabilities == replace(
        NO_CAPABILITIES, several_speakers=True, tells_presence=True, carries_text=True
    )


async def test_the_audio_of_the_connection_is_carried() -> None:
    heard = await heard_while_carrying(
        mumble_over(FakeClient(received=(audio_from(1, 0), audio_from(1, 1, last=True))))
    )
    assert [type(each) for each in heard if not isinstance(each, SpeakerJoined)] == [Frame, Frame, TransmissionEnded]


async def test_what_is_heard_without_carrying_goes_nowhere() -> None:
    told = Told()
    await mumble_over(FakeClient(received=(audio_from(1, 0),)), told=told).run()
    assert [type(each) for each in told.events] == [Ready, Failed]


async def test_each_connection_sends_the_outgoing_audio_asked_at_the_time_of_the_pull() -> None:
    clients = (FakeClient(), FakeClient())
    mumble = mumble_over(*clients)
    async with carrying(mumble):
        await mumble.run()
        assert sent(clients) == [bytes([42]) * len(TWENTY_MS)] * 2


async def test_nothing_is_sent_while_nothing_is_carried() -> None:
    clients = (FakeClient(),)
    await mumble_over(*clients).run()
    assert sent(clients) == [b""]


async def test_nothing_is_sent_once_the_carrying_is_over() -> None:
    clients = (FakeClient(),)
    mumble = mumble_over(*clients)
    async with carrying(mumble):
        await mumble.run()
    assert sent(clients) == [b""]


async def test_a_connection_tells_it_is_ready_and_its_end_tells_the_transport_is_recovering() -> None:
    told = Told()
    await mumble_over(FakeClient(), FakeClient(), told=told).run()
    assert told.events == [READY, FAILED, READY, FAILED]


async def test_a_disconnection_and_a_reconnection_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await mumble_over(FakeClient(), FakeClient()).run()
    assert [record.message for record in caplog.records] == [
        "disconnected from the transport ('server shut down'), reconnecting",
        "reconnected to the transport",
        "disconnected from the transport ('server shut down'), reconnecting",
    ]


async def written_on(client: FakeClient, text: str) -> bool:
    client.staying, wrote = anyio.Event(), list[bool]()
    mumble = mumble_over(client)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(mumble.run)
        await anyio.wait_all_tasks_blocked()
        wrote.append(await mumble.write(text))
        client.staying.set()
    return wrote[0]


async def test_a_message_is_written_in_the_channel_of_the_bridge() -> None:
    client = FakeClient()
    assert (await written_on(client, "It's <b> & down."), client.written) == (
        True,
        [("It's &lt;b&gt; &amp; down.", (USERS[3].channel_id,))],
    )


async def test_a_message_a_closing_connection_refuses_is_not_written(caplog: pytest.LogCaptureFixture) -> None:
    wrote = await written_on(FakeClient(close_reason=GONE), "Down.")
    assert (wrote, "the message could not be written" in caplog.text) == (False, True)


async def test_no_message_is_written_before_the_server_says_who_the_bridge_is() -> None:
    assert not await written_on(FakeClient(state=ServerState()), "Down.")


async def test_no_message_is_written_without_a_connection() -> None:
    assert not await mumble_over().write("Down.")
