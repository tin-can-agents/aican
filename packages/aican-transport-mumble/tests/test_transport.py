from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace

import anyio
import pytest
from aican_kernel.events import Event, Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_transport.capabilities import NO_CAPABILITIES
from aican_transport.received import Frame, Received, Speaker, SpeakerJoined, SpeakerLeft, Stalled, TransmissionEnded
from aican_transport_mumble.transport import (
    Client,
    Counted,
    Heard,
    Mumble,
    Recovery,
    Stall,
    pump,
    recovered,
    skipped,
    speaker_of,
    stall,
)
from pymumble_rev import ServerState, User, events, opus
from pymumble_rev.audio import AudioSource

pytestmark = pytest.mark.anyio

SPEAKER_HASH = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
USERS = {
    1: User(session=1, name="marc", cert_hash=SPEAKER_HASH),
    2: User(session=2, name="marc", cert_hash="someone else"),
    3: User(session=3, name="claude"),
    4: User(session=4, name="guest"),
}
MARC = Speaker(id=SPEAKER_HASH, name="marc")
TWENTY_MS = bytes(1920)
PATIENCE = 5.0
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

    async def events(self) -> AsyncIterator[events.Event]:
        for event in self.received:
            yield event

    def play(self, source: AudioSource, /) -> None:
        self.playing.append(source)


def clocked(*arrivals: float) -> Callable[[], float]:
    return iter(arrivals).__next__


def steady() -> float:
    return 42.0


async def pumped(*received: events.Event, clock: Callable[[], float] = steady) -> list[Received]:
    carried: list[Received] = []
    await pump(FakeClient(received=received), carried.append, clock, Counted())
    return carried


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


def arrived(at: float, frame_number: int, *, last: bool = False) -> Heard:
    return Heard(samples=len(TWENTY_MS) // 2, at=at, frame_number=frame_number, last=last)


def test_the_first_frame_is_never_a_stall() -> None:
    assert stall(None, arrived(1.0, 0)) is None


def test_frames_arriving_every_twenty_milliseconds_are_not_a_stall() -> None:
    assert stall(arrived(1.0, 0), arrived(1.02, 2)) is None


def test_a_long_wait_in_the_middle_of_speech_is_a_stall() -> None:
    assert stall(arrived(1.0, 0), arrived(1.5, 2)) == Stall(waited=0.5, frames_skipped=0)


def test_a_stall_tells_the_frames_skipped() -> None:
    assert stall(arrived(1.0, 0), arrived(1.5, 8)) == Stall(waited=0.5, frames_skipped=6)


def test_the_pause_after_the_end_of_a_transmission_is_not_a_stall() -> None:
    assert stall(arrived(1.0, 0, last=True), arrived(5.0, 2)) is None


def test_nothing_is_skipped_before_the_first_frame() -> None:
    assert skipped(None, arrived(1.0, 7)) == 0


def test_nothing_is_skipped_after_the_end_of_a_transmission() -> None:
    assert skipped(arrived(1.0, 0, last=True), arrived(1.02, 9)) == 0


def test_a_frame_number_that_goes_back_skips_nothing() -> None:
    assert skipped(arrived(1.0, 10), arrived(1.02, 0)) == 0


def test_the_recovery_starts_with_the_audio_of_the_frame_after_the_stall() -> None:
    assert Recovery.after(arrived(1.5, 2)) == Recovery(since=1.5, audio=0.02)


def test_a_frame_within_the_window_adds_its_audio_to_the_recovery() -> None:
    assert recovered(Recovery(since=1.5, audio=0.02), arrived(1.52, 4)) == Recovery(since=1.5, audio=0.04)


def test_a_frame_after_the_window_ends_the_recovery() -> None:
    assert recovered(Recovery(since=1.5, audio=0.02), arrived(1.8, 4)) is None


def test_audio_arriving_at_its_own_pace_recovers_at_real_time() -> None:
    assert Recovery(since=1.5, audio=0.2).pace == pytest.approx(1.0)


def test_held_back_audio_arriving_in_a_burst_recovers_faster_than_real_time() -> None:
    assert Recovery(since=1.5, audio=2.4).pace == pytest.approx(12.0)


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


async def test_a_user_joining_is_carried() -> None:
    assert await pumped(events.UserJoined(user=USERS[1])) == [SpeakerJoined(speaker=MARC)]


async def test_the_bridge_joining_is_not_carried() -> None:
    assert await pumped(events.UserJoined(user=USERS[3])) == []


async def test_a_user_leaving_is_carried() -> None:
    assert await pumped(events.UserLeft(user=USERS[1], actor=None, reason="", ban=False)) == [SpeakerLeft(speaker=MARC)]


async def test_the_bridge_leaving_is_not_carried() -> None:
    assert await pumped(events.UserLeft(user=USERS[3], actor=None, reason="", ban=False)) == []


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


def test_the_transport_trusts_no_capability_but_tells_the_speakers_apart() -> None:
    assert mumble_over().capabilities == replace(NO_CAPABILITIES, several_speakers=True)


async def test_the_audio_of_the_connection_is_carried() -> None:
    heard = await heard_while_carrying(
        mumble_over(FakeClient(received=(audio_from(1, 0), audio_from(1, 1, last=True))))
    )
    assert [type(each) for each in heard] == [Frame, Frame, TransmissionEnded]


async def test_what_the_server_says_of_the_users_is_carried() -> None:
    heard = await heard_while_carrying(mumble_over(FakeClient(received=(events.UserJoined(user=USERS[1]),))))
    assert heard == [SpeakerJoined(speaker=MARC)]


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
