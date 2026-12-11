from dataclasses import dataclass, field

from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks

from aican.configuration.settings import HoldMusicSettings
from aican.entrypoints.speaking.reading import Reader, drawn, reading_of
from aican.features.speaking.abilities.hold_music.domain.reading import Mode, Reading

NOTHING = AudioRefused(reason="nothing")


def track(title: str, *, live: bool = False) -> Track:
    return Track(title=title, artist=None, address=Address(location=title, shown=title), live=live, timeout=None)


@dataclass
class Source:
    passes: list[Tracks | AudioRefused] = field(default_factory=list)

    def tracks(self) -> Tracks | AudioRefused:
        return self.passes.pop(0)

    def find(self, _asked: str, /) -> Tracks | AudioRefused | AudioAmbiguous:
        return NOTHING


ABC = (track("a"), track("b"), track("c"))


def reader(*passes: Tracks | AudioRefused, mode: Mode = Mode.IN_ORDER, repeat: bool = True) -> Reader:
    return Reader(
        source=Source(list(passes)),
        reading=Reading(mode=mode, repeat=repeat),
        draw=lambda tracks: tuple(reversed(tracks)),
    )


def nexts(read: Reader, count: int) -> list[str | AudioRefused | None]:
    read_tracks = [read.next() for _ in range(count)]
    return [each.title if isinstance(each, Track) else each for each in read_tracks]


def test_tracks_are_read_in_order_pass_after_pass() -> None:
    assert nexts(reader(ABC, ABC), 5) == ["a", "b", "c", "a", "b"]


def test_tracks_are_shuffled_by_a_draw() -> None:
    assert nexts(reader(ABC, mode=Mode.SHUFFLED), 3) == ["c", "b", "a"]


def test_a_new_shuffled_pass_never_starts_with_the_last_track() -> None:
    assert nexts(reader((track("a"),), ABC[:2][::-1], mode=Mode.SHUFFLED), 3) == ["a", "b", "a"]


def test_tracks_that_do_not_repeat_end_then_start_over() -> None:
    assert nexts(reader(ABC[:1], ABC[:1], repeat=False), 3) == ["a", None, "a"]


def test_a_live_track_repeats_whatever_is_set() -> None:
    radio = (track("radio", live=True),)
    assert nexts(reader(radio, radio, repeat=False), 2) == ["radio", "radio"]


def test_a_source_that_refuses_is_refused_then_asked_again() -> None:
    assert nexts(reader(NOTHING, ABC), 2) == [NOTHING, "a"]


def test_every_track_is_drawn_once() -> None:
    assert sorted(each.title for each in drawn(ABC)) == ["a", "b", "c"]


def test_the_reading_comes_from_the_settings() -> None:
    settings = HoldMusicSettings.model_validate({"mode": "in_order", "repeat": False})
    assert reading_of(settings) == Reading(mode=Mode.IN_ORDER, repeat=False)
