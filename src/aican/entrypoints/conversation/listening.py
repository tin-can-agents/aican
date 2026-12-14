from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Final

from aican_audio.tones import tones
from aican_transport.audio import RATE

from aican.features.speaking.abilities.mix.domain.channels import Kind

if TYPE_CHECKING:
    from aican.entrypoints.running import Running
    from aican.entrypoints.side_channels import Recorded
    from aican.features.speaking.abilities.mix.implementation.player import Player

HIGH: Final = 880.0
LOW: Final = 440.0
TONE_LASTING: Final = 0.2
TONE_PEAK: Final = 0.25


@cache
def paused_sound() -> bytes:
    return tones((HIGH, LOW), rate=RATE, lasting=TONE_LASTING, peak=TONE_PEAK)


@cache
def resumed_sound() -> bytes:
    return tones((LOW, HIGH), rate=RATE, lasting=TONE_LASTING, peak=TONE_PEAK)


@dataclass(frozen=True, slots=True, kw_only=True)
class ListeningSwitch:
    player: Player
    recording: Recorded
    running: Running

    def _switch(self, *, paused: bool) -> None:
        self.recording.suspended = paused
        self.running.listening_paused = paused
        self.player.pause_listening(paused=paused)

    def pause(self) -> None:
        self._switch(paused=True)
        self.player.play(Kind.SIGNAL, paused_sound())

    def resume(self) -> None:
        self._switch(paused=False)
        self.player.play(Kind.SIGNAL, resumed_sound())

    def await_yes(self, *, pending: bool) -> None:
        self.running.awaiting_yes = pending
