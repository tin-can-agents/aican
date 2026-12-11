from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source.naming import Named, named

from aican_audio_source_playlist.domain.entries import Entry, entries, is_playlist


def _text(path: Path) -> str:
    held = path.read_bytes()
    try:
        return held.decode("utf-8-sig")
    except UnicodeDecodeError:
        return held.decode("latin-1")


def _remote(entry: Entry, timeout: float) -> Track:
    parts = urlsplit(entry.location)
    shown = f"{parts.hostname}{parts.path}"
    address = Address(location=entry.location, shown=shown)
    return Track(title=entry.title or shown, artist=None, address=address, live=entry.live, timeout=timeout)


def _local(entry: Entry, folder: Path) -> Track:
    given = unquote(urlsplit(entry.location).path) if entry.location.lower().startswith("file:") else entry.location
    path = str(folder / given)
    address = Address(location=path, shown=path)
    return Track(title=entry.title or Path(path).name, artist=None, address=address, live=False, timeout=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class Playlists:
    path: Path
    timeout: float

    def _files(self) -> tuple[Path, ...]:
        if not self.path.is_dir():
            return (self.path,)
        return tuple(sorted(path for path in self.path.iterdir() if is_playlist(path.suffix) and path.is_file()))

    def _read(self, path: Path) -> Tracks | AudioRefused:
        if not is_playlist(path.suffix):
            return AudioRefused(reason=f"{path} is neither a playlist, M3U or PLS, nor a folder of them")
        try:
            text = _text(path)
        except OSError as error:
            return AudioRefused(reason=f"{path} cannot be read: {error.strerror}")
        return tuple(
            _remote(entry, self.timeout) if entry.remote else _local(entry, path.parent)
            for entry in entries(path.suffix, text)
        )

    def _given(self, files: tuple[Path, ...]) -> Tracks | AudioRefused:
        read = tuple(self._read(path) for path in files)
        tracks = tuple(track for each in read if not isinstance(each, AudioRefused) for track in each)
        refused = next((each for each in read if isinstance(each, AudioRefused)), None)
        return tracks or refused or AudioRefused(reason=f"{self.path} holds nothing to play")

    def tracks(self) -> Tracks | AudioRefused:
        return self._given(self._files())

    def find(self, asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        files = self._files()
        if Path(asked) in files:
            return self._given((Path(asked),))
        match named(asked, tuple(Named(name=path.stem, full=path.name, what=path) for path in files)):
            case Named(what=path):
                return self._given((path,))
            case refused:
                return refused
