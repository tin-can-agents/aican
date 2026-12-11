from aican_audio_source_subsonic.domain.protocol import Kind, Resource, Song, SubsonicRefused, searched, songs_of
from hypothesis import given
from hypothesis import strategies as st

anything: st.SearchStrategy[object] = st.recursive(
    st.one_of(st.none(), st.integers(), st.text()),
    lambda inner: st.one_of(st.lists(inner), st.dictionaries(st.sampled_from(["subsonic-response", "status"]), inner)),
)
songs = st.lists(st.builds(Song, id=st.text(), title=st.text(), artist=st.text()))


@given(anything)
def test_any_answer_gives_songs_or_a_refusal(body: object) -> None:
    assert isinstance(songs_of(body, ("album", "song")), tuple | SubsonicRefused)


@given(songs)
def test_every_song_is_kept_in_order(given_songs: list[Song]) -> None:
    items = [{"id": song.id, "title": song.title, "artist": song.artist} for song in given_songs]
    body = {"subsonic-response": {"status": "ok", "album": {"song": items}}}
    assert songs_of(body, ("album", "song")) == tuple(given_songs)


@given(st.sampled_from(Kind), st.from_regex(r"[A-Z][a-z]{1,8}( [a-z]{3,8})?", fullmatch=True))
def test_the_full_name_of_a_resource_is_searched_by_its_name(kind: Kind, name: str) -> None:
    assert searched(Resource(kind=kind, id="1", name=name, artist=None).full) == name
