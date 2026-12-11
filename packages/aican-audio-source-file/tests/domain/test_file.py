from aican_audio_source.audio import Address, AudioRefused, Track
from aican_audio_source_file.domain.file import AudioFile

PATH = "/music/Hold me.v2.mp3"
MUSIC = AudioFile(path=PATH)
TRACK = Track(title="Hold me.v2.mp3", artist=None, address=Address(location=PATH, shown=PATH), live=False, timeout=None)


def test_the_file_is_its_only_track() -> None:
    assert MUSIC.tracks() == (TRACK,)


def test_the_file_is_found_by_its_path() -> None:
    assert MUSIC.find(PATH) == (TRACK,)


def test_the_file_is_found_by_its_name() -> None:
    assert MUSIC.find("hold me") == (TRACK,)


def test_the_file_is_found_by_its_whole_name() -> None:
    assert MUSIC.find("hold me v2 mp3") == (TRACK,)


def test_another_file_is_refused() -> None:
    assert MUSIC.find("/music/other.ogg") == AudioRefused(reason="nothing is named /music/other.ogg")


def test_a_path_that_names_nothing_plain_is_found_whole() -> None:
    assert AudioFile(path="/-/_.-").find("/-/_.-") == AudioFile(path="/-/_.-").tracks()
