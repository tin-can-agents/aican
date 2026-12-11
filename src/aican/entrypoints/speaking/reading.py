import secrets
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican_audio_source.audio import AudioRefused, Track

from aican.features.speaking.abilities.hold_music.domain.reading import (
    Mode,
    Queue,
    Reading,
    nothing_queued,
    over,
    passing,
    taken,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from aican_audio_source.ports import AudioSource

    from aican.configuration.settings import HoldMusicSettings, StartupMusicSettings


def drawn(tracks: tuple[Track, ...]) -> tuple[Track, ...]:
    return tuple(secrets.SystemRandom().sample(tracks, len(tracks)))


def _key(track: Track) -> str:
    return track.address.shown


def reading_of(settings: HoldMusicSettings | StartupMusicSettings) -> Reading:
    return Reading(mode=Mode(settings.mode), repeat=settings.repeat)


def _nothing() -> Queue[Track]:
    return nothing_queued()


@dataclass(slots=True, kw_only=True)
class Reader:
    source: AudioSource
    reading: Reading
    draw: Callable[[tuple[Track, ...]], tuple[Track, ...]] = drawn
    queue: Queue[Track] = field(default_factory=_nothing)

    def _over(self) -> bool:
        live = self.queue.last is not None and self.queue.last.live
        return not live and over(self.queue, self.reading)

    def _passed(self) -> AudioRefused | None:
        match self.source.tracks():
            case AudioRefused() as refused:
                return refused
            case tracks:
                self.queue = passing(self.queue, self.reading, tracks, self.draw, _key)
                return None

    def next(self) -> Track | AudioRefused | None:
        if self._over():
            self.queue = _nothing()
            return None
        refused = None if self.queue.ahead else self._passed()
        if refused is not None:
            return refused
        self.queue = taken(self.queue)
        return self.queue.last
