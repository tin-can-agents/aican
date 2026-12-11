from aican_audio_source.audio import Address, Track

SIGNED = Address(
    location="https://music.example.org/stream?id=1&t=secret", shown="https://music.example.org/stream?id=1"
)


def track(artist: str | None) -> Track:
    return Track(title="So What", artist=artist, address=SIGNED, live=False, timeout=None)


def test_an_address_never_shows_its_location() -> None:
    assert "secret" not in repr(SIGNED)


def test_a_track_never_shows_the_location_of_its_address() -> None:
    assert "secret" not in repr(track("Miles Davis"))


def test_a_track_is_labelled_with_its_artist_and_title() -> None:
    assert track("Miles Davis").label == "Miles Davis - So What"


def test_a_track_without_an_artist_is_labelled_with_its_title() -> None:
    assert track(None).label == "So What"


def test_a_track_is_known_by_what_its_address_shows() -> None:
    assert track(None).key == SIGNED.shown
