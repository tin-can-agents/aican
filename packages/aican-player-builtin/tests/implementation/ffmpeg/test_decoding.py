from pathlib import Path

from aican_player.track import Track
from aican_player_builtin.implementation.ffmpeg.decoding import Broken, decoded


def reason(location: str, timeout: float | None) -> str:
    (broken,) = decoded(Track(location=location, shown="the song", live=False, timeout=timeout), 0.0)
    assert isinstance(broken, Broken)
    return broken.reason


def test_a_file_that_cannot_be_read_says_why(tmp_path: Path) -> None:
    assert "No such file" in reason(str(tmp_path / "song.mp3"), None)


def test_an_address_that_cannot_be_read_says_what_it_shows_alone() -> None:
    told = reason("http://127.0.0.1:9/stream?t=secret", 1.0)
    assert ("secret" in told, "the song" in told) == (False, True)
