import pytest
from aican_audio_source_subsonic.domain.protocol import (
    ALBUM_SONGS,
    ALBUMS,
    GENRE_SONGS,
    GENRES,
    PLAYLIST_SONGS,
    PLAYLISTS,
    RANDOM_SONGS,
    Kind,
    Path,
    Resource,
    Song,
    SubsonicRefused,
    random_songs_query,
    resources_of,
    searched,
    signature,
    transcoding_query,
)
from aican_audio_source_subsonic.domain.protocol import songs_of as songs_at


def answer(body: object) -> object:
    return {"subsonic-response": body}


def random_songs(*songs: object) -> object:
    return answer({"status": "ok", "version": "1.16.1", "randomSongs": {"song": list(songs)}})


def songs_of(body: object) -> tuple[Song, ...] | SubsonicRefused:
    return songs_at(body, RANDOM_SONGS)


JAZZ = {"id": "s1", "title": "So What", "artist": "Miles Davis", "duration": 562}


TOKEN_AND_SALT = ("26719a", "c19b2d")


def test_a_request_is_signed_with_the_user_the_token_the_salt_the_version_the_client_and_json() -> None:
    token, salt = TOKEN_AND_SALT
    assert dict(signature(user="marc", token=token, salt=salt, client="aican")) == {
        "u": "marc",
        "t": "26719a",
        "s": "c19b2d",
        "v": "1.16.1",
        "c": "aican",
        "f": "json",
    }


def test_random_songs_are_read_with_their_id_title_and_artist() -> None:
    assert songs_of(random_songs(JAZZ)) == (Song(id="s1", title="So What", artist="Miles Davis"),)


def test_a_song_without_an_artist_is_kept_without_one() -> None:
    assert songs_of(random_songs({"id": "s2", "title": "Untitled"})) == (Song(id="s2", title="Untitled", artist=None),)


def test_a_song_without_an_id_is_left_out() -> None:
    assert songs_of(random_songs({"title": "Lost"}, JAZZ)) == (Song(id="s1", title="So What", artist="Miles Davis"),)


def test_a_song_whose_title_is_not_a_text_is_left_out() -> None:
    assert songs_of(random_songs({"id": "s3", "title": 3})) == ()


def test_an_artist_that_is_not_a_text_counts_as_none() -> None:
    assert songs_of(random_songs({"id": "s4", "title": "Blue", "artist": 4})) == (
        Song(id="s4", title="Blue", artist=None),
    )


def test_songs_that_are_not_a_list_give_no_song() -> None:
    assert songs_of(answer({"status": "ok", "randomSongs": {"song": 1}})) == ()


def test_an_empty_library_gives_no_song() -> None:
    assert songs_of(answer({"status": "ok", "randomSongs": {}})) == ()


def test_a_failed_answer_is_refused_with_the_servers_message() -> None:
    failed = answer({"status": "failed", "error": {"code": 40, "message": "Wrong username or password"}})
    assert songs_of(failed) == SubsonicRefused(reason="the server refused: Wrong username or password (40)")


def test_a_failed_answer_without_its_error_is_refused_all_the_same() -> None:
    assert songs_of(answer({"status": "failed"})) == SubsonicRefused(reason="the server refused without saying why")


def test_an_answer_that_is_not_subsonic_is_refused() -> None:
    assert songs_of({"error": "not found"}) == SubsonicRefused(reason="the answer is not a Subsonic response")


def test_random_songs_are_asked_by_batches_of_the_size_set() -> None:
    assert random_songs_query(size=50, genre=None, from_year=None, to_year=None, music_folder_id=None) == (
        ("size", "50"),
    )


def test_random_songs_are_asked_with_every_filter_set() -> None:
    assert random_songs_query(size=10, genre="Jazz", from_year=1959, to_year=1969, music_folder_id="2") == (
        ("size", "10"),
        ("genre", "Jazz"),
        ("fromYear", "1959"),
        ("toYear", "1969"),
        ("musicFolderId", "2"),
    )


def test_a_stream_is_left_to_the_server_without_a_format_or_bit_rate() -> None:
    assert transcoding_query(stream_format=None, max_bit_rate=None) == ()


def test_a_stream_is_asked_in_the_format_and_bit_rate_set() -> None:
    assert transcoding_query(stream_format="opus", max_bit_rate=96) == (("format", "opus"), ("maxBitRate", "96"))


@pytest.mark.parametrize("body", [None, 1, "text", [], {}, {"status": 1}, {"status": "ok", "randomSongs": []}])
def test_any_answer_gives_songs_or_a_refusal(body: object) -> None:
    assert isinstance(songs_of(answer(body)), tuple | SubsonicRefused)


def test_every_well_formed_song_is_kept_in_order() -> None:
    songs = [{"id": "1", "title": "a"}, {"id": "2", "title": "b", "artist": "c"}]
    assert songs_of(answer({"status": "ok", "randomSongs": {"song": songs}})) == (
        Song(id="1", title="a", artist=None),
        Song(id="2", title="b", artist="c"),
    )


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (PLAYLIST_SONGS, {"playlist": {"entry": [JAZZ]}}),
        (ALBUM_SONGS, {"album": {"song": [JAZZ]}}),
        (GENRE_SONGS, {"songsByGenre": {"song": [JAZZ]}}),
    ],
)
def test_songs_are_read_where_each_answer_holds_them(path: Path, body: dict[str, object]) -> None:
    assert songs_at(answer({"status": "ok", **body}), path) == (Song(id="s1", title="So What", artist="Miles Davis"),)


def resource(kind: Kind, identifier: str, name: str, artist: str | None = None) -> Resource:
    return Resource(kind=kind, id=identifier, name=name, artist=artist)


def test_playlists_are_read_with_their_id_and_name() -> None:
    body = answer({"status": "ok", "playlists": {"playlist": [{"id": "p1", "name": "Jazz"}, {"id": "p2"}, 3]}})
    assert resources_of(body, Kind.PLAYLIST, PLAYLISTS) == (resource(Kind.PLAYLIST, "p1", "Jazz"),)


def test_albums_are_read_with_their_artist() -> None:
    album = {"id": "a1", "name": "Kind of Blue", "artist": "Miles Davis"}
    body = answer({"status": "ok", "searchResult3": {"album": [album]}})
    assert resources_of(body, Kind.ALBUM, ALBUMS) == (resource(Kind.ALBUM, "a1", "Kind of Blue", "Miles Davis"),)


def test_genres_are_read_with_their_name_for_an_id() -> None:
    body = answer({"status": "ok", "genres": {"genre": [{"value": "Jazz", "songCount": 3}]}})
    assert resources_of(body, Kind.GENRE, GENRES) == (resource(Kind.GENRE, "Jazz", "Jazz"),)


def test_a_refusal_gives_no_resource() -> None:
    assert isinstance(resources_of(answer({"status": "failed"}), Kind.GENRE, GENRES), SubsonicRefused)


def test_a_resource_is_named_in_full_with_its_kind() -> None:
    assert resource(Kind.PLAYLIST, "p1", "Jazz").full == "playlist Jazz"


def test_an_album_is_named_in_full_with_its_artist() -> None:
    assert resource(Kind.ALBUM, "a1", "Kind of Blue", "Miles Davis").full == "album Kind of Blue by Miles Davis"


@pytest.mark.parametrize(
    ("asked", "words"),
    [
        ("Kind of Blue", "Kind of Blue"),
        ("album Kind of Blue by Miles Davis", "Kind of Blue"),
        ("Artist Miles Davis", "Miles Davis"),
        ("stand by me", "stand by me"),
        ("albums", "albums"),
    ],
)
def test_a_name_is_searched_without_its_kind_nor_its_artist(asked: str, words: str) -> None:
    assert searched(asked) == words
