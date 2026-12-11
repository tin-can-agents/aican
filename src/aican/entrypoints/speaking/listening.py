import logging
from dataclasses import replace
from typing import TYPE_CHECKING, Final, assert_never

from aican_assistant import ports
from aican_audio_source import audio as contract

from aican.entrypoints.speaking.background import LISTENING, Asked, asked_of, drawn, several, whole
from aican.entrypoints.speaking.effects import HOLD_MUSIC
from aican.features.speaking.abilities.background.domain.reading import Mode
from aican.features.speaking.abilities.background.implementation.background import Reader

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican_audio_source.audio import Track
    from aican_audio_source.ports import AudioSource

    from aican.entrypoints.speaking.background import Found, Music, SourceSwitch
    from aican.features.speaking.abilities.background.domain.reading import Reading

TOLD: Final = 10

logger = logging.getLogger(__name__)


def _done(text: str) -> ports.Listened:
    return ports.Listened(text=text, refused=False)


def _refused(text: str) -> ports.Listened:
    return ports.Listened(text=text, refused=True)


NOTHING_STARTED: Final = _refused("the bridge is still starting: ask again in a moment")


def _asked(name: str) -> Callable[[AudioSource], Found]:
    return (lambda source: source.find(name)) if name else whole


def _reading(asked: ports.Listen, reading: Reading) -> Reading:
    mode = reading.mode if asked.shuffled is None else _mode(shuffled=asked.shuffled)
    return replace(reading, mode=mode, repeat=reading.repeat if asked.repeat is None else asked.repeat)


def _mode(*, shuffled: bool) -> Mode:
    return Mode.SHUFFLED if shuffled else Mode.IN_ORDER


def _first(names: tuple[str, ...]) -> tuple[str, ...]:
    return names if len(names) <= TOLD else (*names[:TOLD], f"and {len(names) - TOLD} more")


def _source(music: Music) -> SourceSwitch:
    return music.hold if music.listening.current is None else music.listening


def _listen_to(music: Music, asked: ports.Listen, tracks: tuple[Track, ...]) -> ports.Listened:
    reader = Reader(
        name=LISTENING,
        source=Asked(switch=_source(music), ask=_asked(asked.name)),
        reading=_reading(asked, music.listening_reading),
        resumes=False,
        draw=drawn,
    )
    reader.give(tracks)
    music.background.listen(reader)
    labels = tuple(track.label for track in reader.queue.ahead)
    return _done(f"listening to {'; '.join(_first(labels))}")


async def listened(music: Music, asked: ports.Listen) -> ports.Listened:
    match await asked_of(_source(music), _asked(asked.name)):
        case contract.AudioRefused(reason=reason):
            logger.warning("nothing to listen to: %s", reason)
            return _refused(reason)
        case contract.AudioAmbiguous(names=names):
            return _refused(f"{several(_first(names))}. Ask the user which one.")
        case tracks:
            return _listen_to(music, asked, tracks)


def _read(music: Music, *, mode: Mode | None, repeat: bool | None) -> ports.Listened:
    background = music.background
    reader = background.wanted or background.defaults.get(HOLD_MUSIC)
    if reader is None:
        return _refused("nothing is set to be listened to")
    reading = reader.reading
    reader.read(reading.mode if mode is None else mode, repeat=reading.repeat if repeat is None else repeat)
    return _done(f"{reader.name}: {reader.reading.mode.value}, {'repeated' if reader.reading.repeat else 'once'}")


async def controlled(music: Music, order: ports.ListeningOrder) -> ports.Listened:
    match order:
        case ports.ListeningOrder.PAUSE:
            return _done("paused") if await music.background.pause() else _refused("nothing is playing to pause")
        case ports.ListeningOrder.RESUME:
            return _done("resumed") if await music.background.resume() else _refused("nothing is there to resume")
        case ports.ListeningOrder.STOP:
            return _done("stopped") if music.background.stop() else _refused("nothing is listened to")
        case ports.ListeningOrder.SHUFFLE | ports.ListeningOrder.IN_ORDER:
            return _read(music, mode=_mode(shuffled=order is ports.ListeningOrder.SHUFFLE), repeat=None)
        case ports.ListeningOrder.REPEAT | ports.ListeningOrder.ONCE:
            return _read(music, mode=None, repeat=order is ports.ListeningOrder.REPEAT)
        case _:
            assert_never(order)


class ListeningDesk:
    def __init__(self) -> None:
        self.music: Music | None = None

    async def listen(self, asked: ports.Listen) -> ports.Listened:
        return NOTHING_STARTED if self.music is None else await listened(self.music, asked)

    async def control(self, order: ports.ListeningOrder) -> ports.Listened:
        return NOTHING_STARTED if self.music is None else await controlled(self.music, order)
