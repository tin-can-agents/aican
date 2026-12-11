from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx
from aican_audio_source.audio import AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source_subsonic.implementation.http.availability import Availability
from aican_audio_source_subsonic.implementation.http.library import SubsonicLibrary
from aican_audio_source_subsonic.implementation.http.server import SubsonicServer

WORD = "sesame"
URL = "https://navidrome.example.org"


def song(identifier: str, title: str) -> dict[str, str]:
    return {"id": identifier, "title": title, "artist": "Miles Davis"}


ANSWERS: Mapping[str, dict[str, object]] = {
    "getRandomSongs": {"randomSongs": {"song": [song("s1", "So What"), song("s2", "Blue in Green")]}},
    "getPlaylists": {
        "playlists": {
            "playlist": [{"id": "p1", "name": "Jazz"}, {"id": "p2", "name": "Road"}, {"id": "p3", "name": "Road"}]
        }
    },
    "search3": {
        "searchResult3": {
            "album": [{"id": "a1", "name": "Kind of Blue", "artist": "Miles Davis"}],
            "artist": [{"id": "m1", "name": "Miles Davis"}],
        }
    },
    "getGenres": {"genres": {"genre": [{"value": "Jazz"}, {"value": "Rock"}]}},
    "getPlaylist?id=p1": {"playlist": {"entry": [song("s3", "Nardis")]}},
    "getAlbum?id=a1": {"album": {"song": [song("s1", "So What")]}},
    "getAlbum?id=a2": {"album": {"song": [song("s4", "Solea")]}},
    "getArtist?id=m1": {"artist": {"album": [{"id": "a1", "name": "Blue"}, {"id": "a2", "name": "Spain"}]}},
    "getSongsByGenre": {"songsByGenre": {"song": [song("s5", "Roxanne")]}},
}


@dataclass
class Server:
    answers: Mapping[str, dict[str, object]]
    asked: list[httpx.URL] = field(default_factory=list)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request.url)
        name = request.url.path.removeprefix("/rest/")
        answer = self.answers.get(f"{name}?id={request.url.params.get('id')}", self.answers.get(name))
        body = {"status": "failed"} if answer is None else {"status": "ok", **answer}
        return httpx.Response(200, json={"subsonic-response": body})


def library(
    server: Server, *, playlist: str | None = None, filters: tuple[tuple[str, str], ...] = ()
) -> SubsonicLibrary:
    return SubsonicLibrary(
        server=SubsonicServer(
            url=URL,
            user="marc",
            password=WORD,
            http=httpx.Client(transport=httpx.MockTransport(server)),
            availability=Availability(ready=lambda: None, failed=lambda _reason: None),
            salt=lambda: "c19b2d",
        ),
        playlist=playlist,
        filters=filters,
        transcoding=(("format", "opus"),),
        timeout=3.0,
    )


def serving(**kept: dict[str, object]) -> Server:
    return Server({**ANSWERS, **kept})


def without(name: str) -> Server:
    return Server({each: answer for each, answer in ANSWERS.items() if each != name})


def titles(found: Tracks | AudioRefused | AudioAmbiguous) -> list[str]:
    assert isinstance(found, tuple)
    return [track.title for track in found]


def first(found: Tracks | AudioRefused | AudioAmbiguous) -> Track:
    assert isinstance(found, tuple)
    return found[0]


def test_random_songs_of_the_whole_library_are_given_by_default() -> None:
    assert titles(library(Server(ANSWERS)).tracks()) == ["So What", "Blue in Green"]


def test_random_songs_are_asked_with_the_filters_set() -> None:
    server = Server(ANSWERS)
    _ = library(server, filters=(("genre", "Jazz"),)).tracks()
    assert (server.asked[0].path, server.asked[0].params["genre"]) == ("/rest/getRandomSongs", "Jazz")


def test_a_song_is_a_track_with_its_artist() -> None:
    track = first(library(Server(ANSWERS)).tracks())
    assert (track.label, track.live, track.timeout) == ("Miles Davis - So What", False, 3.0)


def test_a_song_is_read_from_its_stream_in_the_format_set() -> None:
    location = httpx.URL(first(library(Server(ANSWERS)).tracks()).address.location)
    assert (location.path, location.params["id"], location.params["format"]) == ("/rest/stream", "s1", "opus")


def test_a_song_shows_its_address_without_what_signs_it() -> None:
    assert first(library(Server(ANSWERS)).tracks()).address.shown == f"{URL}/rest/stream?id=s1"


def test_a_library_without_songs_is_refused() -> None:
    assert library(serving(getRandomSongs={})).tracks() == AudioRefused(
        reason="navidrome.example.org has no song to play"
    )


def test_a_server_that_refuses_is_refused() -> None:
    assert isinstance(library(without("getRandomSongs")).tracks(), AudioRefused)


def test_the_playlist_set_is_played_rather_than_the_whole_library() -> None:
    assert titles(library(Server(ANSWERS), playlist="jazz").tracks()) == ["Nardis"]


def test_a_playlist_set_that_the_server_does_not_have_is_refused() -> None:
    assert library(Server(ANSWERS), playlist="rock").tracks() == AudioRefused(reason="nothing is named rock")


def test_a_playlist_set_that_several_bear_is_refused() -> None:
    assert library(Server(ANSWERS), playlist="road").tracks() == AudioRefused(
        reason="several playlists are named road: playlist Road, playlist Road"
    )


def test_a_playlist_is_found_by_its_name() -> None:
    assert titles(library(Server(ANSWERS)).find("playlist jazz")) == ["Nardis"]


def test_an_album_is_found_by_its_name() -> None:
    assert titles(library(Server(ANSWERS)).find("kind of blue")) == ["So What"]


def test_an_artist_is_found_with_the_songs_of_every_album() -> None:
    assert titles(library(Server(ANSWERS)).find("Miles Davis")) == ["So What", "Solea"]


def test_a_genre_is_found_by_its_name() -> None:
    assert titles(library(Server(ANSWERS)).find("rock")) == ["Roxanne"]


def test_a_name_borne_by_a_playlist_and_a_genre_is_ambiguous() -> None:
    assert library(Server(ANSWERS)).find("jazz") == AudioAmbiguous(names=("playlist Jazz", "genre Jazz"))


def test_the_server_is_searched_for_the_name_alone() -> None:
    server = Server(ANSWERS)
    _ = library(server).find("album Kind of Blue by Miles Davis")
    assert server.asked[1].params["query"] == "Kind of Blue"


def test_a_name_that_nothing_bears_is_refused() -> None:
    assert library(Server(ANSWERS)).find("bossa") == AudioRefused(reason="nothing is named bossa")


def test_a_search_that_the_server_refuses_is_refused() -> None:
    assert isinstance(library(without("getGenres")).find("jazz"), AudioRefused)


def test_an_artist_whose_albums_the_server_refuses_is_refused() -> None:
    assert isinstance(library(without("getArtist?id=m1")).find("Miles Davis"), AudioRefused)


def test_an_artist_with_an_album_the_server_refuses_is_refused() -> None:
    assert isinstance(library(without("getAlbum?id=a2")).find("Miles Davis"), AudioRefused)
