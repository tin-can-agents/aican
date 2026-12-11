from aican_audio_source_stream.domain.stream import AudioStream
from hypothesis import given
from hypothesis import strategies as st


@given(st.text(min_size=1), st.text())
def test_a_stream_never_shows_the_location_it_is_read_from(location: str, name: str) -> None:
    (track,) = AudioStream(location=location, name=name, timeout=1.0).tracks()
    assert (track.address.location, track.address.shown, track.title) == (location, name, name)
