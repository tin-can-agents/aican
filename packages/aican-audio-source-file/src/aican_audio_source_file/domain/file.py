from dataclasses import dataclass

from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source.naming import Named, named


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioFile:
    path: str

    def _track(self) -> Track:
        name = self.path.rpartition("/")[2]
        address = Address(location=self.path, shown=self.path)
        return Track(title=name, artist=None, address=address, live=False, timeout=None)

    def tracks(self) -> Tracks:
        return (self._track(),)

    def find(self, asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        if asked == self.path:
            return self.tracks()
        track = self._track()
        match named(asked, (Named(name=track.title, full=track.title, what=track),)):
            case Named(what=found):
                return (found,)
            case refused:
                return refused
