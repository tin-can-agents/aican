from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import aclosing, asynccontextmanager
from dataclasses import dataclass, field
from itertools import pairwise
from typing import override

import anyio
import pytest
from aican_transport.audio import BLOCK_BYTES
from aican_transport.received import Speaker
from aican_transport_livekit.domain.call import (
    Connected,
    Decrypted,
    Entered,
    Event,
    Gone,
    Interrupted,
    Lost,
    Muted,
    Published,
    Subscribed,
    Talking,
    Track,
    Undecryptable,
    Unsubscribed,
)
from aican_transport_livekit.implementation.rtc.engine import LiveKitRoom, connected, livekit_room
from aican_transport_livekit.implementation.rtc.transport import CallLostError, Ticket
from livekit import rtc
from livekit.rtc.participant import PublishTrackError
from livekit.rtc.room import EventTypes

pytestmark = pytest.mark.anyio

OPAQUE = "opaque"
TICKET = Ticket(
    url="wss://livekit.example.org", token=OPAQUE, key=b"a key", attributes={"aican.call_key.1.phone": "wrapped"}
)
MARC = Speaker(id="phone", name="Marc")
TWENTY_MS = b"\x10\x00" * BLOCK_BYTES
GCM = rtc.EncryptionType.GCM
CLEAR = rtc.EncryptionType.NONE
PATIENCE = 5.0


@dataclass
class FakePublication:
    sid: str = "TR_1"
    kind: rtc.TrackKind.ValueType = rtc.TrackKind.KIND_AUDIO
    encryption_type: rtc.EncryptionType.ValueType = GCM
    subscribed: list[bool] = field(default_factory=list[bool])

    @property
    def set_subscribed(self) -> Callable[[bool], None]:
        return self.subscribed.append


@dataclass
class FakeParticipant:
    identity: str = "phone"
    name: str = "Marc"
    track_publications: Mapping[str, FakePublication] = field(default_factory=dict[str, FakePublication])


@dataclass
class FakeLocalParticipant:
    publication: FakePublication = field(default_factory=FakePublication)
    refuses: bool = False
    attributes: dict[str, str] = field(default_factory=dict[str, str])
    options: list[rtc.TrackPublishOptions] = field(default_factory=list[rtc.TrackPublishOptions])

    async def set_attributes(self, attributes: dict[str, str], /) -> None:
        await anyio.lowlevel.checkpoint()
        self.attributes.update(attributes)

    async def publish_track(self, _track: rtc.LocalAudioTrack, options: rtc.TrackPublishOptions, /) -> FakePublication:
        await anyio.lowlevel.checkpoint()
        self.options.append(options)
        if self.refuses:
            message = "no permission"
            raise PublishTrackError(message)
        return self.publication


class FakeEngine(rtc.EventEmitter[EventTypes]):
    def __init__(
        self,
        *,
        voice: FakeLocalParticipant | None = None,
        participants: tuple[FakeParticipant, ...] = (),
        refusal: str | None = None,
    ) -> None:
        super().__init__()
        self.local_participant: FakeLocalParticipant = voice or FakeLocalParticipant()
        self.remote_participants: dict[str, FakeParticipant] = {each.identity: each for each in participants}
        self.refusal: str | None = refusal
        self.connections: list[tuple[str, str, rtc.RoomOptions]] = []
        self.left: int = 0

    async def connect(self, url: str, token: str, options: rtc.RoomOptions, /) -> None:
        await anyio.lowlevel.checkpoint()
        self.connections.append((url, token, options))
        if self.refusal is not None:
            raise rtc.ConnectError(self.refusal)

    async def disconnect(self) -> None:
        await anyio.lowlevel.checkpoint()
        self.left += 1
        self.emit("disconnected", rtc.DisconnectReason.CLIENT_INITIATED)


class NeverLeaving(FakeEngine):
    @override
    async def disconnect(self) -> None:
        await anyio.lowlevel.checkpoint()


@asynccontextmanager
async def joined(engine: FakeEngine) -> AsyncGenerator[LiveKitRoom]:
    with anyio.fail_after(PATIENCE):
        async with connected(TICKET, queue_size_ms=60, engine=lambda: engine) as room:
            yield room


async def told(room: LiveKitRoom, count: int) -> list[Event]:
    events = room.events()
    return [await anext(events) for _ in range(count)]


async def told_after(engine: FakeEngine, event: EventTypes, *arguments: object) -> Event:
    async with joined(engine) as room:
        initial = len(engine.remote_participants)
        engine.emit(event, *arguments)
        return (await told(room, initial + 2))[-1]


async def refused(engine: FakeEngine) -> str:
    with pytest.raises(CallLostError) as error:
        async with joined(engine):
            pass
    return str(error.value)


def track(*, audio: bool = True, encrypted: bool = True) -> Track:
    return Track(id="TR_1", speaker=MARC, audio=audio, encrypted=encrypted)


def options_of(engine: FakeEngine) -> rtc.RoomOptions:
    return engine.connections[0][2]


def a_track(source: rtc.AudioSource) -> rtc.LocalAudioTrack:
    return rtc.LocalAudioTrack.create_audio_track("voice", source)


async def test_the_room_is_livekits_own() -> None:
    assert isinstance(livekit_room(), rtc.Room)


async def test_the_room_is_joined_with_the_ticket() -> None:
    engine = FakeEngine()
    async with joined(engine):
        pass
    assert engine.connections[0][:2] == (TICKET.url, TICKET.token)


async def test_the_call_is_encrypted_with_the_key_of_the_ticket() -> None:
    engine = FakeEngine()
    async with joined(engine):
        pass
    encryption = options_of(engine).encryption
    assert encryption is not None
    assert encryption.key_provider_options.shared_key == TICKET.key


async def test_no_track_is_subscribed_to_unasked() -> None:
    engine = FakeEngine()
    async with joined(engine):
        pass
    assert not options_of(engine).auto_subscribe


async def test_the_voice_is_published_as_a_microphone() -> None:
    voice = FakeLocalParticipant()
    async with joined(FakeEngine(voice=voice)):
        pass
    assert [options.source for options in voice.options] == [rtc.TrackSource.SOURCE_MICROPHONE]


async def test_the_wrapped_keys_are_shown_to_the_room() -> None:
    voice = FakeLocalParticipant()
    async with joined(FakeEngine(voice=voice)):
        pass
    assert voice.attributes == {"aican.call_key.1.phone": "wrapped"}


async def test_a_room_joined_is_told() -> None:
    async with joined(FakeEngine()) as room:
        assert await told(room, 1) == [Connected()]


async def test_those_already_there_are_told_with_their_tracks() -> None:
    marc = FakeParticipant(track_publications={"TR_1": FakePublication()})
    async with joined(FakeEngine(participants=(marc,))) as room:
        assert await told(room, 3) == [Connected(), Entered(speaker=MARC), Published(track=track())]


async def test_the_room_is_left_at_the_end() -> None:
    engine = FakeEngine()
    async with joined(engine):
        pass
    assert engine.left == 1


async def test_a_room_that_could_not_be_joined_loses_the_call() -> None:
    assert await refused(FakeEngine(refusal="engine: unreachable")) == "engine: unreachable"


async def test_the_token_is_never_told() -> None:
    assert await refused(FakeEngine(refusal="wss://x/rtc?access_token=opaque")) == ("wss://x/rtc?access_token=[token]")


async def test_a_voice_the_server_refuses_loses_the_call() -> None:
    assert await refused(FakeEngine(voice=FakeLocalParticipant(refuses=True))) == "no permission"


async def test_a_voice_the_server_would_not_keep_encrypted_loses_the_call() -> None:
    voice = FakeLocalParticipant(publication=FakePublication(encryption_type=CLEAR))
    assert await refused(FakeEngine(voice=voice)) == "the server does not keep the bridge's voice encrypted"


async def test_a_voice_published_again_in_clear_loses_the_call() -> None:
    assert await told_after(
        FakeEngine(), "local_track_republished", FakePublication(encryption_type=CLEAR), "TR_0"
    ) == Lost(reason="the server does not keep the bridge's voice encrypted")


async def test_a_voice_published_again_encrypted_changes_nothing() -> None:
    engine = FakeEngine()
    async with joined(engine) as room:
        engine.emit("local_track_republished", FakePublication(), "TR_0")
        engine.emit("reconnecting")
        assert await told(room, 2) == [Connected(), Interrupted()]


async def test_nothing_is_told_after_a_call_is_lost() -> None:
    engine = FakeEngine()
    async with joined(engine) as room:
        engine.emit("disconnected", rtc.DisconnectReason.SERVER_SHUTDOWN)
        engine.emit("reconnecting")
        assert [event async for event in room.events()] == [Connected(), Lost(reason="SERVER_SHUTDOWN")]


async def test_a_room_left_tells_nothing_more() -> None:
    engine = NeverLeaving()
    async with joined(engine):
        pass
    engine.emit("reconnecting")
    assert engine.left == 0


async def test_a_participant_without_a_name_is_called_by_its_identity() -> None:
    assert await told_after(FakeEngine(), "participant_connected", FakeParticipant(name="")) == Entered(
        speaker=Speaker(id="phone", name="phone")
    )


@pytest.mark.parametrize(
    ("event", "arguments", "expected"),
    [
        ("participant_connected", (FakeParticipant(),), Entered(speaker=MARC)),
        ("participant_disconnected", (FakeParticipant(),), Gone(speaker=MARC)),
        ("track_published", (FakePublication(), FakeParticipant()), Published(track=track())),
        (
            "track_published",
            (FakePublication(encryption_type=CLEAR), FakeParticipant()),
            Published(track=track(encrypted=False)),
        ),
        (
            "track_published",
            (FakePublication(kind=rtc.TrackKind.KIND_VIDEO), FakeParticipant()),
            Published(track=track(audio=False)),
        ),
        ("track_subscribed", (None, FakePublication(), FakeParticipant()), Subscribed(track=track())),
        ("track_unsubscribed", (None, FakePublication(), FakeParticipant()), Unsubscribed(speaker=MARC)),
        ("track_muted", (FakeParticipant(), FakePublication()), Muted(speaker=MARC)),
        ("active_speakers_changed", ([FakeParticipant()],), Talking(speaker=MARC)),
        ("reconnecting", (), Interrupted()),
        ("reconnected", (), Connected()),
        ("disconnected", (rtc.DisconnectReason.SERVER_SHUTDOWN,), Lost(reason="SERVER_SHUTDOWN")),
    ],
)
async def test_what_happens_in_the_room_is_told(
    event: EventTypes, arguments: tuple[object, ...], expected: Event
) -> None:
    assert await told_after(FakeEngine(), event, *arguments) == expected


async def test_a_sound_decrypted_is_told() -> None:
    marc = FakeParticipant()
    engine = FakeEngine(participants=(marc,))
    assert await told_after(engine, "e2ee_state_changed", marc, rtc.EncryptionState.OK) == Decrypted(speaker=MARC)


@pytest.mark.parametrize("state", ["NEW", "MISSING_KEY", "DECRYPTION_FAILED", "KEY_RATCHETED", "INTERNAL_ERROR"])
async def test_a_sound_the_key_does_not_decrypt_is_told(state: str) -> None:
    marc = FakeParticipant()
    engine = FakeEngine(participants=(marc,))
    assert await told_after(engine, "e2ee_state_changed", marc, rtc.EncryptionState.Value(state)) == Undecryptable(
        speaker=MARC, reason=state
    )


@pytest.mark.parametrize("participant", [None, FakeParticipant(identity="aican")])
async def test_the_encryption_of_the_bridges_own_voice_is_not_told(participant: FakeParticipant | None) -> None:
    engine = FakeEngine()
    async with joined(engine) as room:
        engine.emit("e2ee_state_changed", participant, rtc.EncryptionState.OK)
        engine.emit("reconnecting")
        assert await told(room, 2) == [Connected(), Interrupted()]


async def test_only_the_track_asked_for_is_subscribed_to() -> None:
    asked, other = FakePublication(), FakePublication(sid="TR_2")
    marc = FakeParticipant(track_publications={"TR_2": other, "TR_1": asked})
    async with joined(FakeEngine(participants=(marc,))) as room:
        room.subscribe("TR_1")
    assert (asked.subscribed, other.subscribed) == ([True], [])


async def test_a_track_is_heard_in_blocks_of_ten_milliseconds() -> None:
    engine = FakeEngine()
    async with joined(engine) as room:
        source = rtc.AudioSource(48_000, 1, queue_size_ms=60)
        engine.emit("track_subscribed", a_track(source), FakePublication(), FakeParticipant())
        blocks = await heard_from(room, source, 3)
        await source.aclose()
    assert [len(block) for block in blocks] == [BLOCK_BYTES] * 3


async def heard_from(room: LiveKitRoom, source: rtc.AudioSource, count: int) -> list[bytes]:
    blocks: list[bytes] = []
    async with anyio.create_task_group() as tasks, aclosing(room.heard("TR_1")) as heard:
        _ = tasks.start_soon(_sounding, source)
        blocks.extend([await anext(heard) for _ in range(count)])
        tasks.cancel_scope.cancel()
    return blocks


async def _sounding(source: rtc.AudioSource) -> None:
    while True:
        await source.capture_frame(rtc.AudioFrame(TWENTY_MS, 48_000, 1, 960))


async def test_livekit_sets_the_pace_of_what_is_sent() -> None:
    async with joined(FakeEngine()) as room:
        times = [anyio.current_time()]
        for _ in range(10):
            await room.send(TWENTY_MS)
            times.append(anyio.current_time())
    assert sum(after - before for before, after in pairwise(times)) >= 0.1


async def test_what_waits_in_the_queue_never_lasts_much_longer_than_the_queue() -> None:
    async with joined(FakeEngine()) as room:
        for _ in range(10):
            await room.send(TWENTY_MS)
        assert 0.0 <= room.queued <= 0.1


async def test_what_is_cleared_is_not_sent() -> None:
    async with joined(FakeEngine()) as room:
        await room.send(TWENTY_MS)
        room.clear()
        assert room.queued == pytest.approx(0.0)
