from aican_recording.ports import Stream
from aican_recording_files.domain.streams import described, kept_streams
from hypothesis import given
from hypothesis import strategies as st


@given(st.frozensets(st.sampled_from(Stream), min_size=1))
def test_every_stream_kept_is_named_once(streams: frozenset[Stream]) -> None:
    assert sorted(described(streams).split(", ")) == sorted(stream.value for stream in streams)


@given(st.frozensets(st.sampled_from(Stream)))
def test_the_streams_chosen_are_those_kept(streams: frozenset[Stream]) -> None:
    assert kept_streams(heard=Stream.HEARD in streams, played=Stream.PLAYED in streams) == streams
