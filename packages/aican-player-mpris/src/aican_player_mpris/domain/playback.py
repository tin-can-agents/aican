from dataclasses import dataclass, replace

PLAYING = "Playing"
STOPPED = "Stopped"


@dataclass(frozen=True, slots=True, kw_only=True)
class Playback:
    started: bool
    over: bool


NOT_STARTED = Playback(started=False, over=False)


def told(playback: Playback, status: str) -> Playback:
    if status == PLAYING:
        return replace(playback, started=True)
    return replace(playback, over=playback.over or (playback.started and status == STOPPED))


def gone(playback: Playback) -> Playback:
    return replace(playback, over=True)
