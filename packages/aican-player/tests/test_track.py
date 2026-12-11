from aican_player.track import Track


def test_a_track_never_shows_its_location() -> None:
    track = Track(location="https://example.org/a?t=secret", shown="https://example.org/a", live=False, timeout=None)
    assert repr(track) == "Track('https://example.org/a')"
