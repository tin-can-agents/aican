from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING, Final, Protocol

import anyio
from aican_transport.audio import CHANNELS, RATE, WIDTH
from aican_transport.received import Speaker
from livekit import rtc
from livekit.rtc.participant import PublishTrackError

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
from aican_transport_livekit.implementation.rtc.transport import CallLostError, Ticket

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, AsyncIterator, Callable, Mapping

    from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream
    from livekit.rtc.room import EventTypes

VOICE: Final = "voice"
UNENCRYPTED_VOICE: Final = "the server does not keep the bridge's voice encrypted"
LEAVE_WITHIN: Final = 5.0
HELD: Final = 8


class _Publication(Protocol):
    @property
    def sid(self) -> str: ...
    @property
    def kind(self) -> rtc.TrackKind.ValueType: ...
    @property
    def encryption_type(self) -> rtc.EncryptionType.ValueType: ...


class _RemotePublication(_Publication, Protocol):
    @property
    def set_subscribed(self) -> Callable[[bool], None]: ...


class _Participant(Protocol):
    @property
    def identity(self) -> str: ...
    @property
    def name(self) -> str: ...


class _RemoteParticipant(_Participant, Protocol):
    @property
    def track_publications(self) -> Mapping[str, _RemotePublication]: ...


class _LocalParticipant(Protocol):
    async def set_attributes(self, attributes: dict[str, str], /) -> None: ...
    async def publish_track(self, track: rtc.LocalAudioTrack, options: rtc.TrackPublishOptions, /) -> _Publication: ...


class Engine(Protocol):
    @property
    def local_participant(self) -> _LocalParticipant: ...
    @property
    def remote_participants(self) -> Mapping[str, _RemoteParticipant]: ...
    def on(self, event: EventTypes, callback: Callable[..., None], /) -> object: ...
    async def connect(self, url: str, token: str, options: rtc.RoomOptions, /) -> None: ...
    async def disconnect(self) -> None: ...


def livekit_room() -> Engine:
    return rtc.Room()


def _speaker(participant: _Participant) -> Speaker:
    return Speaker(id=participant.identity, name=participant.name or participant.identity)


def _track(publication: _Publication, participant: _Participant) -> Track:
    return Track(
        id=publication.sid,
        speaker=_speaker(participant),
        audio=publication.kind == rtc.TrackKind.KIND_AUDIO,
        encrypted=_is_encrypted(publication),
    )


def _is_encrypted(publication: _Publication) -> bool:
    return publication.encryption_type != rtc.EncryptionType.NONE


def _options(key: bytes) -> rtc.RoomOptions:
    return rtc.RoomOptions(
        auto_subscribe=False,
        encryption=rtc.E2EEOptions(key_provider_options=rtc.KeyProviderOptions(shared_key=key)),
    )


class LiveKitRoom:
    def __init__(self, engine: Engine, source: rtc.AudioSource) -> None:
        self._engine: Engine = engine
        self._source: rtc.AudioSource = source
        self._tracks: dict[str, rtc.Track] = {}
        streams = anyio.create_memory_object_stream[Event](float("inf"))
        self._telling: MemoryObjectSendStream[Event] = streams[0]
        self._told: MemoryObjectReceiveStream[Event] = streams[1]
        _ = engine.on("participant_connected", self._entered)
        _ = engine.on("participant_disconnected", self._gone)
        _ = engine.on("track_published", self._published)
        _ = engine.on("track_subscribed", self._subscribed)
        _ = engine.on("track_unsubscribed", self._unsubscribed)
        _ = engine.on("track_muted", self._muted)
        _ = engine.on("active_speakers_changed", self._talking)
        _ = engine.on("e2ee_state_changed", self._secured)
        _ = engine.on("reconnecting", self._interrupted)
        _ = engine.on("reconnected", self._connected)
        _ = engine.on("local_track_republished", self._republished)
        _ = engine.on("disconnected", self._disconnected)

    @property
    def queued(self) -> float:
        return self._source.queued_duration

    async def join(self, ticket: Ticket) -> None:
        track = rtc.LocalAudioTrack.create_audio_track(VOICE, self._source)
        try:
            await self._engine.connect(ticket.url, ticket.token, _options(ticket.key))
            await self._engine.local_participant.set_attributes(dict(ticket.attributes))
            publication = await self._engine.local_participant.publish_track(
                track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
            )
        except (rtc.ConnectError, PublishTrackError) as error:
            raise CallLostError(str(error).replace(ticket.token, "[token]")) from None
        if not _is_encrypted(publication):
            raise CallLostError(UNENCRYPTED_VOICE)
        self._connected()
        for participant in self._engine.remote_participants.values():
            self._entered(participant)
            for each in participant.track_publications.values():
                self._published(each, participant)

    async def leave(self) -> None:
        with anyio.move_on_after(LEAVE_WITHIN, shield=True):
            await self._engine.disconnect()
        self._telling.close()
        self._told.close()

    async def events(self) -> AsyncIterator[Event]:
        async for event in self._told:
            yield event

    def subscribe(self, track_id: str, /) -> None:
        for participant in self._engine.remote_participants.values():
            for publication in participant.track_publications.values():
                if publication.sid == track_id:
                    publication.set_subscribed(True)

    async def heard(self, track_id: str, /) -> AsyncGenerator[bytes]:
        stream = rtc.AudioStream(self._tracks[track_id], sample_rate=RATE, num_channels=CHANNELS, capacity=HELD)
        try:
            async for event in stream:
                yield event.frame.data.tobytes()
        finally:
            with anyio.CancelScope(shield=True):
                await stream.aclose()

    async def send(self, pcm: bytes, /) -> None:
        await self._source.capture_frame(rtc.AudioFrame(pcm, RATE, CHANNELS, len(pcm) // WIDTH))

    def clear(self) -> None:
        self._source.clear_queue()

    def _tell(self, event: Event) -> None:
        with suppress(anyio.ClosedResourceError, anyio.BrokenResourceError):
            self._telling.send_nowait(event)

    def _entered(self, participant: _Participant) -> None:
        self._tell(Entered(speaker=_speaker(participant)))

    def _gone(self, participant: _Participant) -> None:
        self._tell(Gone(speaker=_speaker(participant)))

    def _published(self, publication: _Publication, participant: _Participant) -> None:
        self._tell(Published(track=_track(publication, participant)))

    def _subscribed(self, track: rtc.Track, publication: _Publication, participant: _Participant) -> None:
        self._tracks[publication.sid] = track
        self._tell(Subscribed(track=_track(publication, participant)))

    def _unsubscribed(self, _track: rtc.Track, _publication: _Publication, participant: _Participant) -> None:
        self._tell(Unsubscribed(speaker=_speaker(participant)))

    def _muted(self, participant: _Participant, _publication: _Publication) -> None:
        self._tell(Muted(speaker=_speaker(participant)))

    def _talking(self, participants: list[_Participant]) -> None:
        for participant in participants:
            self._tell(Talking(speaker=_speaker(participant)))

    def _secured(self, participant: _Participant | None, state: rtc.EncryptionState.ValueType) -> None:
        if participant is None or participant.identity not in self._engine.remote_participants:
            return
        speaker = _speaker(participant)
        if state == rtc.EncryptionState.OK:
            self._tell(Decrypted(speaker=speaker))
        else:
            self._tell(Undecryptable(speaker=speaker, reason=rtc.EncryptionState.Name(state)))

    def _interrupted(self) -> None:
        self._tell(Interrupted())

    def _connected(self) -> None:
        self._tell(Connected())

    def _republished(self, publication: _Publication, _previous: str) -> None:
        if not _is_encrypted(publication):
            self._end(UNENCRYPTED_VOICE)

    def _disconnected(self, reason: rtc.DisconnectReason.ValueType) -> None:
        self._end(rtc.DisconnectReason.Name(reason))

    def _end(self, reason: str) -> None:
        self._tell(Lost(reason=reason))
        self._telling.close()


@asynccontextmanager
async def connected(
    ticket: Ticket, *, queue_size_ms: int, engine: Callable[[], Engine] = livekit_room
) -> AsyncGenerator[LiveKitRoom]:
    source = rtc.AudioSource(RATE, CHANNELS, queue_size_ms=queue_size_ms)
    room = LiveKitRoom(engine(), source)
    try:
        await room.join(ticket)
        yield room
    finally:
        await room.leave()
        await source.aclose()
