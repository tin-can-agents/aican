from pathlib import Path

from aican_audio_source.audio import Address, Track

from aican.entrypoints.speaking.decoding import audio_of
from aican.features.speaking.domain.audio import Audio, AudioUnreadable

SIGNED = "http://127.0.0.1:9/stream?t=secret"


def track(location: str, *, live: bool = False, timeout: float | None = None) -> Track:
    address = Address(location=location, shown="the song")
    return Track(title="Song", artist="Singer", address=address, live=live, timeout=timeout)


def reason(audio: Audio) -> str:
    (broken,) = audio.frames
    assert isinstance(broken, AudioUnreadable)
    return broken.reason


def test_the_audio_of_a_track_bears_its_label() -> None:
    assert audio_of(track("/song.mp3")).name == "Singer - Song"


def test_the_audio_of_a_live_track_is_live() -> None:
    assert audio_of(track("/song.mp3", live=True)).live


def test_a_file_that_cannot_be_read_says_why(tmp_path: Path) -> None:
    assert "No such file" in reason(audio_of(track(str(tmp_path / "song.mp3"))))


def test_an_address_that_cannot_be_read_says_what_it_shows_alone() -> None:
    told = reason(audio_of(track(SIGNED, timeout=1.0)))
    assert ("secret" in told, "the song" in told) == (False, True)
