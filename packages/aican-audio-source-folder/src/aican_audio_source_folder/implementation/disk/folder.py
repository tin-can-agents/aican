from dataclasses import dataclass
from pathlib import Path

from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source.naming import Named, named

from aican_audio_source_folder.domain.files import AUDIO_SUFFIXES, AudioFile, is_audio, nameable


def _track(path: str) -> Track:
    address = Address(location=path, shown=path)
    return Track(title=Path(path).name, artist=None, address=address, live=False, timeout=None)


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioFolder:
    directories: tuple[Path, ...]
    subfolders: bool

    def _listed(self) -> str:
        return ", ".join(str(directory) for directory in self.directories)

    def _inside(self, found: Path) -> bool:
        return any(found.is_relative_to(directory.resolve()) for directory in self.directories)

    def _files(self) -> tuple[AudioFile, ...]:
        pattern = "**/*" if self.subfolders else "*"
        return tuple(
            AudioFile(directory=str(directory), parts=path.relative_to(directory).parts)
            for directory in self.directories
            for path in sorted(directory.glob(pattern))
            if is_audio(path.name) and path.is_file()
        )

    def _at(self, asked: str) -> Tracks | AudioRefused:
        found = Path(asked).resolve()
        if not self._inside(found):
            return AudioRefused(reason=f"{asked} is outside {self._listed()}, where the audio must be")
        if not is_audio(found.name):
            return AudioRefused(
                reason=f"{asked} is not an audio file: its name must end with {', '.join(AUDIO_SUFFIXES)}"
            )
        if not found.is_file():
            return AudioRefused(reason=f"{asked} is not a file")
        return (_track(str(found)),)

    def find(self, asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        if Path(asked).is_absolute():
            return self._at(asked)
        match named(asked, nameable(self._files())):
            case Named(what=files):
                return tuple(_track(file.path) for file in files)
            case refused:
                return refused

    def tracks(self) -> Tracks | AudioRefused:
        files = self._files()
        if not files:
            return AudioRefused(reason=f"{self._listed()} holds no audio file")
        return tuple(_track(file.path) for file in files)
