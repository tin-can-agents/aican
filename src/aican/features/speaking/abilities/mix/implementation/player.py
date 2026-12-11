import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from aican.features.speaking.abilities.mix.domain.channels import UNTREATED, Flow, Kind, channels
from aican.features.speaking.abilities.mix.domain.levels import AtLimit
from aican.features.speaking.abilities.mix.domain.mixing import (
    Mix,
    ahead,
    drop,
    empty_mix,
    gain,
    hear,
    hushed,
    left,
    pause_listening,
    pull,
    queue,
    queue_uninterruptible,
    retuned,
    set_aside,
    stop,
    trimmed,
    turn_paused,
)
from aican.features.speaking.abilities.mix.domain.played import Pause, Played

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from aican.features.speaking.abilities.mix.domain.channels import Channel
    from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
    from aican.features.speaking.abilities.mix.domain.levels import Direction
    from aican.features.speaking.abilities.mix.domain.ports import Hushes, Master, Pauses, Reference

logger = logging.getLogger(__name__)


def _unheard(_played: Played, /) -> None:
    return None


def _untold(_pause: Pause, /) -> None:
    return None


def _unhushed(_hushed: frozenset[Kind], /) -> None:
    return None


@dataclass(slots=True, kw_only=True)
class Player:
    clock: Callable[[], float]
    master: Master
    reference: Reference = field(default=_unheard)
    pauses: Pauses = field(default=_untold)
    hushes: Hushes = field(default=_unhushed)
    mix: Mix = field(default_factory=lambda: empty_mix(channels=channels(UNTREATED), ducking=None, held=None))
    paused: bool = False
    hushed: frozenset[Kind] = frozenset()

    def _tell_start(self, kind: Kind) -> None:
        if self.mix.channels[kind].flow is Flow.IN_TURN and not ahead(self.mix):
            logger.info("playback starts")

    def play(self, kind: Kind, pcm: bytes) -> None:
        self._tell_start(kind)
        self.mix = queue(self.mix, kind, pcm)

    def play_uninterruptible(self, kind: Kind, pcm: bytes) -> None:
        self._tell_start(kind)
        self.mix = queue_uninterruptible(self.mix, kind, pcm)

    def stop(self, kind: Kind) -> None:
        self.mix = stop(self.mix, kind)

    def drop(self, kind: Kind) -> None:
        self.mix = drop(self.mix, kind)

    def queued(self, kind: Kind) -> int:
        return left(self.mix, kind)

    def set_aside(self, kind: Kind, *, aside: bool) -> None:
        logger.info("%s %s", kind.name.lower(), "set aside" if aside else "brought back")
        self.mix = set_aside(self.mix, kind, aside=aside)

    def hear(self, *, talking: bool) -> None:
        self.mix = hear(self.mix, talking=talking)

    def pause_listening(self, *, paused: bool) -> None:
        logger.info("listening %s", "paused" if paused else "resumed")
        self.mix = pause_listening(self.mix, paused=paused)

    def retune(self, *, channels: Mapping[Kind, Channel], ducking: DuckingRules, held: int) -> None:
        self.mix = retuned(self.mix, channels=channels, ducking=ducking, held=held)

    def trim(self, kind: Kind, direction: Direction) -> bool:
        moved = trimmed(self.mix, kind, direction)
        if isinstance(moved, AtLimit):
            logger.info(
                "%s already at its %s, %.1f dB from its settings",
                kind.name.lower(),
                moved.bound.name.lower(),
                moved.offset,
            )
            return False
        self.mix = moved
        logger.info(
            "%s at %.1f dB from its settings, gain %.3f", kind.name.lower(), moved.offsets[kind], gain(moved, kind)
        )
        return True

    def __call__(self, size: int, due: float, /) -> bytes:
        summed, self.mix = pull(self.mix, size)
        pcm = self.master(summed, size)
        if pcm:
            self.reference(Played(pcm=pcm, at=due))
        self._tell_pause()
        self._tell_hush()
        return pcm

    def _tell_hush(self) -> None:
        now = hushed(self.mix)
        if now != self.hushed:
            self.hushed = now
            logger.info("hushed: %s", ", ".join(sorted(kind.name.lower() for kind in now)) or "none")
            self.hushes(now)

    def _tell_pause(self) -> None:
        paused = turn_paused(self.mix)
        if paused != self.paused:
            self.paused = paused
            logger.info("playback %s", "paused" if paused else "resumed")
            self.pauses(Pause(paused=paused, at=self.clock()))

    def output(self, kind: Kind) -> Outlet:
        return Outlet(player=self, kind=kind)


@dataclass(frozen=True, slots=True, kw_only=True)
class Outlet:
    player: Player
    kind: Kind

    def play(self, pcm: bytes) -> None:
        self.player.play(self.kind, pcm)

    def play_uninterruptible(self, pcm: bytes) -> None:
        self.player.play_uninterruptible(self.kind, pcm)

    def stop(self) -> None:
        self.player.stop(self.kind)

    def drop(self) -> None:
        self.player.drop(self.kind)

    def queued(self) -> int:
        return self.player.queued(self.kind)

    def set_aside(self, *, aside: bool) -> None:
        self.player.set_aside(self.kind, aside=aside)
