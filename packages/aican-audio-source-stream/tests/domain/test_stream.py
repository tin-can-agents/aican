from aican_audio_source.audio import Address, AudioRefused, Track
from aican_audio_source_stream.domain.stream import AudioStream

LOCATION = "https://listener:secret@icecast.example.org/radio.mp3?token=abc"
NAME = "icecast.example.org/radio.mp3"
RADIO = AudioStream(location=LOCATION, name=NAME, timeout=3.0)
TRACK = Track(title=NAME, artist=None, address=Address(location=LOCATION, shown=NAME), live=True, timeout=3.0)


def test_the_stream_is_a_live_track_named_after_its_host_and_path_alone() -> None:
    assert RADIO.tracks() == (TRACK,)


def test_the_stream_is_found_by_its_name() -> None:
    assert RADIO.find("icecast radio") == (TRACK,)


def test_a_file_is_refused() -> None:
    assert RADIO.find("/music/hold.ogg") == AudioRefused(reason="nothing is named /music/hold.ogg")
