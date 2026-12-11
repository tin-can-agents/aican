from dataclasses import dataclass

from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source.naming import Named, named


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioStream:
    location: str
    name: str
    timeout: float

    def tracks(self) -> Tracks:
        address = Address(location=self.location, shown=self.name)
        return (Track(title=self.name, artist=None, address=address, live=True, timeout=self.timeout),)

    def find(self, asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        match named(asked, (Named(name=self.name, full=self.name, what=self.tracks()),)):
            case Named(what=tracks):
                return tracks
            case refused:
                return refused
