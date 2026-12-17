import logging
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final, Protocol, assert_never, cast

import anyio
from aican_kernel.adapter import Context
from aican_kernel.discovery import Unfit, Unknown
from aican_transport.discovery import transport_adapter
from aican_transport.received import (
    Frame,
    Overrun,
    Speaker,
    SpeakerJoined,
    SpeakerLeft,
    Speaking,
    Stalled,
    TransmissionEnded,
    Underrun,
    Written,
)

from aican.configuration.reload import keeps_adapter
from aican.entrypoints.lifecycle import Refusal, published, tried
from aican.features.conversation.domain.turn_taking import (
    TransportKept,
    TransportLost,
    TransportSwitchAsked,
    TransportSwitched,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Publish
    from aican_transport.ports import Outgoing, Transport, TransportAdapter
    from anyio.abc import ObjectReceiveStream

    from aican.configuration.settings import TransportSettings
    from aican.entrypoints.lifecycle import Switched, Tried, Watch
    from aican.features.conversation.domain.turn_taking import Event

logger = logging.getLogger(__name__)

TRANSPORT: Final = "transport"


def adapter_of(settings: TransportSettings) -> TransportAdapter:
    match transport_adapter(settings.adapter):
        case Unknown() | Unfit():
            message = f"the transport {settings.adapter} is not an installed adapter"
            raise LookupError(message)
        case adapter:
            return adapter


def section_of(settings: TransportSettings) -> Mapping[str, object]:
    return cast("Mapping[str, object]", settings.tables().get(settings.adapter, {}))


def opened_transport(settings: TransportSettings, context: Context) -> AbstractAsyncContextManager[Transport]:
    return adapter_of(settings).opened(section_of(settings), context)


def _is_listened(listened: frozenset[str], speaker: Speaker) -> bool:
    return not listened or speaker.id in listened


@dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    frames: Callable[[Frame], Awaitable[None]]
    stalled: Callable[[float], None]
    arrived: Callable[[str], None]
    departed: Callable[[str], None]


def _silence(_size: int, _due: float, /) -> bytes:
    return b""


async def _unheard(_frame: Frame) -> None:
    return None


def _untold(_waited: float) -> None:
    return None


@dataclass(slots=True, kw_only=True)
class Exchange:
    outgoing: Outgoing = field(default=_silence)
    frames: Callable[[Frame], Awaitable[None]] = field(default=_unheard)
    stalled: Callable[[float], None] = field(default=_untold)

    def sent(self, size: int, due: float, /) -> bytes:
        return self.outgoing(size, due)

    async def heard(self, frame: Frame) -> None:
        await self.frames(frame)

    def waited(self, waited: float) -> None:
        self.stalled(waited)


def _on_presence(each: TransmissionEnded | Speaking | SpeakerJoined | SpeakerLeft, told: Told, *, heard: bool) -> None:
    match each:
        case TransmissionEnded(speaker=speaker) if not heard:
            logger.info("ignored a transmission from %r, speaker %s", speaker.name, speaker.id)
        case SpeakerJoined(speaker=speaker) if heard:
            told.arrived(speaker.id)
        case SpeakerLeft(speaker=speaker) if heard:
            told.departed(speaker.id)
        case _:
            pass


def _on_queue(each: Stalled | Overrun | Underrun, told: Told) -> None:
    match each:
        case Stalled(waited=waited):
            told.stalled(waited)
        case Overrun(dropped=dropped):
            logger.warning("the transport dropped %d samples of audio: its queue was full", dropped)
        case Underrun(missed=missed):
            logger.warning("the transport missed %d samples of audio to send", missed)
        case _:
            assert_never(each)


async def carry(transport: Transport, outgoing: Outgoing, told: Told, listened: frozenset[str], adapter: str) -> None:
    if not listened:
        logger.warning("transport.%s.listened is empty: the bridge listens to everyone on the transport", adapter)
    async with aclosing(transport.carry(outgoing)) as received:
        async for each in received:
            match each:
                case Frame(speaker=speaker):
                    if _is_listened(listened, speaker):
                        await told.frames(each)
                case TransmissionEnded() | Speaking() | SpeakerJoined() | SpeakerLeft():
                    _on_presence(each, told, heard=_is_listened(listened, each.speaker))
                case Written(speaker=speaker):
                    logger.info(
                        "a message written by %r, speaker %s, is not read: the bridge reads no written message",
                        speaker.name,
                        speaker.id,
                    )
                case Stalled() | Overrun() | Underrun():
                    _on_queue(each, told)
                case _:
                    assert_never(each)


@dataclass(slots=True, kw_only=True)
class Carrier:
    settings: TransportSettings
    due: anyio.Event = field(default_factory=anyio.Event)

    def expected(self) -> anyio.Event:
        self.due = anyio.Event()
        return self.due

    def handed_over(self) -> None:
        self.due.set()


async def _carried_in_place(transports: Switched[Transport], outgoing: Outgoing, told: Told, carrier: Carrier) -> None:
    tenure = transports.held()
    chosen = carrier.settings
    try:
        async with anyio.create_task_group() as carrying:
            listened = chosen.chosen_table().listened
            _ = carrying.start_soon(carry, tenure.port, outgoing, told, listened, chosen.adapter)
            await tenure.replaced.wait()
            carrying.cancel_scope.cancel()
    finally:
        tenure.released()


async def carried(transports: Switched[Transport], outgoing: Outgoing, told: Told, carrier: Carrier) -> None:
    while True:
        await _carried_in_place(transports, outgoing, told, carrier)


class PresenceTold(Protocol):
    def __call__(self, *, tells_presence: bool) -> None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class TransportSwitch:
    transports: Switched[Transport]
    carrier: Carrier
    watch: Watch
    changed: PresenceTold


def _opening(settings: TransportSettings) -> Callable[[Publish], AbstractAsyncContextManager[Transport]]:
    def opening(publish: Publish) -> AbstractAsyncContextManager[Transport]:
        context = Context(brick=TRANSPORT, clock=anyio.current_time, publish=publish)
        return published(TRANSPORT, opened_transport(settings, context), publish)

    return opening


async def _tried(switch: TransportSwitch, settings: TransportSettings, publish: Publish) -> Tried[Transport] | Refusal:
    try:
        return await tried(switch.transports, _opening(settings), publish)
    except (LookupError, OSError, RuntimeError, ValueError) as error:
        return Refusal(reason=f"{type(error).__name__}: {error}")


async def _kept(switch: TransportSwitch, tell: Callable[[Event], Awaitable[None]]) -> None:
    if not await switch.watch.is_ready():
        logger.warning("the transport kept is not ready either: the conversation waits for it to come back")
        await tell(TransportLost())
        await switch.watch.until_ready()
    await tell(TransportKept())


async def switched_transport(
    switch: TransportSwitch,
    settings: TransportSettings,
    tell: Callable[[Event], Awaitable[None]],
    publish: Publish,
) -> TransportSettings:
    running = switch.carrier.settings
    if keeps_adapter(running, settings):
        switch.carrier.settings = settings
        return settings
    due = switch.carrier.expected()
    await tell(TransportSwitchAsked())
    match await _tried(switch, settings, publish):
        case Refusal(reason=reason):
            logger.warning("the transport %s is kept, %s cannot open: %s", running.adapter, settings.adapter, reason)
            await _kept(switch, tell)
            return running
        case standby:
            await due.wait()
            switch.carrier.settings = settings
            await standby.hand_over()
            switch.changed(tells_presence=standby.port.capabilities.tells_presence)
            await tell(TransportSwitched())
            logger.info("the transport switched from %s to %s", running.adapter, settings.adapter)
            return settings


async def written(transports: Switched[Transport], text: str) -> bool:
    return await transports.current.write(text)


async def _receive_or_none(frames: ObjectReceiveStream[Frame], patience: float) -> Frame | None:
    with anyio.move_on_after(patience):
        return await frames.receive()
    return None


async def with_pauses(frames: ObjectReceiveStream[Frame], patience: float) -> AsyncGenerator[Frame | None]:
    try:
        while True:
            yield await _receive_or_none(frames, patience)
    except anyio.EndOfStream:
        return
