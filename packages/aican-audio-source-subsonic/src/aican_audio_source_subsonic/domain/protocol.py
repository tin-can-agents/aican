import re
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Final, TypeIs

if TYPE_CHECKING:
    from collections.abc import Mapping

API_VERSION: Final = "1.16.1"

type Query = tuple[tuple[str, str], ...]
type Path = tuple[str, ...]


class Kind(Enum):
    PLAYLIST = "playlist"
    ALBUM = "album"
    ARTIST = "artist"
    GENRE = "genre"


RANDOM_SONGS: Final[Path] = ("randomSongs", "song")
PLAYLIST_SONGS: Final[Path] = ("playlist", "entry")
ALBUM_SONGS: Final[Path] = ("album", "song")
GENRE_SONGS: Final[Path] = ("songsByGenre", "song")
PLAYLISTS: Final[Path] = ("playlists", "playlist")
ALBUMS: Final[Path] = ("searchResult3", "album")
ARTISTS: Final[Path] = ("searchResult3", "artist")
ALBUMS_OF_AN_ARTIST: Final[Path] = ("artist", "album")
GENRES: Final[Path] = ("genres", "genre")
OF_A_KIND: Final = re.compile(rf"({'|'.join(kind.value for kind in Kind)})\s+(.*?)(\s+by\s.*)?", re.IGNORECASE)


@dataclass(frozen=True, slots=True, kw_only=True)
class Song:
    id: str
    title: str
    artist: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Resource:
    kind: Kind
    id: str
    name: str
    artist: str | None

    @property
    def full(self) -> str:
        named = f"{self.kind.value} {self.name}"
        return named if self.artist is None else f"{named} by {self.artist}"


@dataclass(frozen=True, slots=True, kw_only=True)
class SubsonicRefused:
    reason: str


def signature(*, user: str, token: str, salt: str, client: str) -> Query:
    return (("u", user), ("t", token), ("s", salt), ("v", API_VERSION), ("c", client), ("f", "json"))


def _present(*pairs: tuple[str, object]) -> Query:
    return tuple((key, str(value)) for key, value in pairs if value is not None)


def random_songs_query(
    *, size: int, genre: str | None, from_year: int | None, to_year: int | None, music_folder_id: str | None
) -> Query:
    return _present(
        ("size", size),
        ("genre", genre),
        ("fromYear", from_year),
        ("toYear", to_year),
        ("musicFolderId", music_folder_id),
    )


def transcoding_query(*, stream_format: str | None, max_bit_rate: int | None) -> Query:
    return _present(("format", stream_format), ("maxBitRate", max_bit_rate))


def _is_table(value: object) -> TypeIs[Mapping[str, object]]:
    return isinstance(value, dict)


def _is_listing(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def _at(value: object, path: Path) -> object:
    if not path:
        return value
    return _at(value.get(path[0]), path[1:]) if _is_table(value) else None


def _listed(body: object, path: Path) -> tuple[object, ...]:
    items = _at(body, ("subsonic-response", *path))
    return tuple(items) if _is_listing(items) else ()


def _refusal(body: object) -> SubsonicRefused | None:
    match body:
        case {"subsonic-response": {"status": "ok"}}:
            return None
        case {"subsonic-response": {"status": "failed", "error": {"code": int() as code, "message": str() as message}}}:
            return SubsonicRefused(reason=f"the server refused: {message} ({code})")
        case {"subsonic-response": {"status": "failed"}}:
            return SubsonicRefused(reason="the server refused without saying why")
        case _:
            return SubsonicRefused(reason="the answer is not a Subsonic response")


def _song(item: object) -> tuple[Song, ...]:
    match item:
        case {"id": str() as identifier, "title": str() as title, "artist": str() as artist}:
            return (Song(id=identifier, title=title, artist=artist),)
        case {"id": str() as identifier, "title": str() as title}:
            return (Song(id=identifier, title=title, artist=None),)
        case _:
            return ()


def songs_of(body: object, path: Path) -> tuple[Song, ...] | SubsonicRefused:
    return _refusal(body) or tuple(song for item in _listed(body, path) for song in _song(item))


def _resource(kind: Kind, item: object) -> tuple[Resource, ...]:
    match item:
        case {"id": str() as identifier, "name": str() as name, "artist": str() as artist}:
            return (Resource(kind=kind, id=identifier, name=name, artist=artist),)
        case {"id": str() as identifier, "name": str() as name}:
            return (Resource(kind=kind, id=identifier, name=name, artist=None),)
        case {"value": str() as name}:
            return (Resource(kind=kind, id=name, name=name, artist=None),)
        case _:
            return ()


def resources_of(body: object, kind: Kind, path: Path) -> tuple[Resource, ...] | SubsonicRefused:
    return _refusal(body) or tuple(resource for item in _listed(body, path) for resource in _resource(kind, item))


def searched(asked: str) -> str:
    match OF_A_KIND.fullmatch(asked):
        case None:
            return asked
        case found:
            return found[2]
