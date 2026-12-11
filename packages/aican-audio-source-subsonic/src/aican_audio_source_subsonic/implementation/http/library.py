from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, assert_never

import httpx
from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source.naming import Named, named

from aican_audio_source_subsonic.domain.protocol import (
    ALBUM_SONGS,
    ALBUMS,
    ALBUMS_OF_AN_ARTIST,
    ARTISTS,
    GENRE_SONGS,
    GENRES,
    PLAYLIST_SONGS,
    PLAYLISTS,
    RANDOM_SONGS,
    Kind,
    Path,
    Query,
    Resource,
    Song,
    resources_of,
    searched,
    songs_of,
)

if TYPE_CHECKING:
    from aican_audio_source_subsonic.implementation.http.server import SubsonicServer

MOST_SONGS: Final = "500"
WHERE: Final[tuple[tuple[str, Kind, Path], ...]] = (
    ("getPlaylists", Kind.PLAYLIST, PLAYLISTS),
    ("search3", Kind.ALBUM, ALBUMS),
    ("search3", Kind.ARTIST, ARTISTS),
    ("getGenres", Kind.GENRE, GENRES),
)

type Songs = tuple[Song, ...] | AudioRefused


def _nameable(resources: tuple[Resource, ...]) -> tuple[Named[Resource], ...]:
    return tuple(Named(name=each.name, full=each.full, what=each) for each in resources)


@dataclass(frozen=True, slots=True, kw_only=True)
class SubsonicLibrary:
    server: SubsonicServer
    playlist: str | None
    filters: Query
    transcoding: Query
    timeout: float

    def _track(self, song: Song) -> Track:
        stream = httpx.URL(self.server.endpoint("stream"))
        address = Address(
            location=str(stream.copy_merge_params(self.server.signed((("id", song.id), *self.transcoding)))),
            shown=str(stream.copy_merge_params({"id": song.id})),
        )
        return Track(title=song.title, artist=song.artist, address=address, live=False, timeout=self.timeout)

    def _tracks(self, songs: Songs) -> Tracks | AudioRefused:
        match songs:
            case AudioRefused() as refused:
                return refused
            case ():
                return AudioRefused(reason=f"{self.server.host} has no song to play")
            case given:
                return tuple(self._track(song) for song in given)

    def _songs(self, name: str, query: Query, path: Path) -> Songs:
        return self.server.asked(name, query, partial(songs_of, path=path))

    def _resources(self, name: str, query: Query, kind: Kind, path: Path) -> tuple[Resource, ...] | AudioRefused:
        return self.server.asked(name, query, partial(resources_of, kind=kind, path=path))

    def _album(self, identifier: str) -> Songs:
        return self._songs("getAlbum", (("id", identifier),), ALBUM_SONGS)

    def _artist(self, identifier: str) -> Songs:
        albums = self._resources("getArtist", (("id", identifier),), Kind.ALBUM, ALBUMS_OF_AN_ARTIST)
        if isinstance(albums, AudioRefused):
            return albums
        each = tuple(self._album(album.id) for album in albums)
        refused = next((songs for songs in each if isinstance(songs, AudioRefused)), None)
        return refused or tuple(song for songs in each if not isinstance(songs, AudioRefused) for song in songs)

    def _of(self, resource: Resource) -> Songs:
        match resource.kind:
            case Kind.PLAYLIST:
                return self._songs("getPlaylist", (("id", resource.id),), PLAYLIST_SONGS)
            case Kind.ALBUM:
                return self._album(resource.id)
            case Kind.ARTIST:
                return self._artist(resource.id)
            case Kind.GENRE:
                return self._songs("getSongsByGenre", (("genre", resource.id), ("count", MOST_SONGS)), GENRE_SONGS)
            case _:
                assert_never(resource.kind)

    def _among(self, asked: str, where: tuple[tuple[str, Kind, Path], ...]) -> Tracks | AudioRefused | AudioAmbiguous:
        query = (("query", searched(asked)), ("songCount", "0"))
        found = tuple(
            self._resources(name, query if name == "search3" else (), kind, path) for name, kind, path in where
        )
        refused = next((each for each in found if isinstance(each, AudioRefused)), None)
        if refused is not None:
            return refused
        resources = tuple(each for given in found if not isinstance(given, AudioRefused) for each in given)
        match named(asked, _nameable(resources)):
            case Named(what=resource):
                return self._tracks(self._of(resource))
            case refusal:
                return refusal

    def _named_playlist(self, playlist: str) -> Tracks | AudioRefused:
        match self._among(playlist, WHERE[:1]):
            case AudioAmbiguous(names=names):
                return AudioRefused(reason=f"several playlists are named {playlist}: {', '.join(names)}")
            case found:
                return found

    def tracks(self) -> Tracks | AudioRefused:
        if self.playlist is not None:
            return self._named_playlist(self.playlist)
        return self._tracks(self._songs("getRandomSongs", self.filters, RANDOM_SONGS))

    def find(self, asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        return self._among(asked, WHERE)
