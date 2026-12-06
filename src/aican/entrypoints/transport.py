import logging
from contextlib import aclosing
from typing import TYPE_CHECKING, Final, assert_never, cast

import anyio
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
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
    from contextlib import AbstractAsyncContextManager

    from aican_kernel.adapter import Context
    from aican_transport.ports import Outgoing, Transport, TransportAdapter
    from anyio.abc import ObjectReceiveStream

    from aican.configuration.settings import TransportSettings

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


async def carry(
    transport: Transport,
    outgoing: Outgoing,
    frames: Callable[[Frame], Awaitable[None]],
    stalled: Callable[[float], None],
    listened: frozenset[str],
) -> None:
    if not listened:
        logger.warning("transport.listened is empty: the bridge listens to everyone on the transport")
    async with aclosing(transport.carry(outgoing)) as received:
        async for each in received:
            match each:
                case Frame(speaker=speaker) if _is_listened(listened, speaker):
                    await frames(each)
                case Frame():
                    pass
                case TransmissionEnded(speaker=speaker) if not _is_listened(listened, speaker):
                    logger.info("ignored a transmission from %r, speaker %s", speaker.name, speaker.id)
                case TransmissionEnded() | Speaking() | SpeakerJoined() | SpeakerLeft():
                    pass
                case Stalled(waited=waited):
                    stalled(waited)
                case Overrun(dropped=dropped):
                    logger.warning("the transport dropped %d samples of audio: its queue was full", dropped)
                case Underrun(missed=missed):
                    logger.warning("the transport missed %d samples of audio to send", missed)
                case _:
                    assert_never(each)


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
