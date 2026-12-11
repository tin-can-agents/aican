from dataclasses import dataclass
from typing import Final

from aican_audio_source.naming import Named

AUDIO_SUFFIXES: Final = (".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav")


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioFile:
    directory: str
    parts: tuple[str, ...]

    @property
    def path(self) -> str:
        return "/".join((self.directory, *self.parts))

    @property
    def name(self) -> str:
        return self.parts[-1]


def is_audio(name: str) -> bool:
    return name.lower().endswith(AUDIO_SUFFIXES)


def _folders(file: AudioFile) -> tuple[tuple[str, tuple[str, ...]], ...]:
    return tuple((file.directory, file.parts[:depth]) for depth in range(1, len(file.parts)))


def _inside(file: AudioFile, directory: str, parts: tuple[str, ...]) -> bool:
    return file.directory == directory and len(file.parts) > len(parts) and file.parts[: len(parts)] == parts


def nameable(files: tuple[AudioFile, ...]) -> tuple[Named[tuple[AudioFile, ...]], ...]:
    folders = dict.fromkeys(folder for file in files for folder in _folders(file))
    return (
        *(
            Named(
                name=parts[-1],
                full="/".join(parts),
                what=tuple(file for file in files if _inside(file, directory, parts)),
            )
            for directory, parts in folders
        ),
        *(Named(name=file.name.rpartition(".")[0], full="/".join(file.parts), what=(file,)) for file in files),
    )
