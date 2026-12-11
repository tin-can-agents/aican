from pathlib import Path

from aican_audio_source.audio import Address, AudioAmbiguous, AudioRefused, Track, Tracks
from aican_audio_source_playlist.implementation.disk.playlists import Playlists


def written(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding=encoding)
    return path


def playlists(path: Path) -> Playlists:
    return Playlists(path=path, timeout=3.0)


def locations(found: Tracks | AudioRefused | AudioAmbiguous) -> list[str]:
    assert isinstance(found, tuple)
    return [track.address.location for track in found]


def only(found: Tracks | AudioRefused) -> Track:
    assert isinstance(found, tuple)
    return found[0]


def test_a_file_of_a_playlist_is_read_from_the_folder_of_the_playlist(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "miles/so what.flac")
    assert locations(playlists(path).tracks()) == [str(tmp_path / "miles" / "so what.flac")]


def test_a_file_with_an_absolute_path_is_read_from_it(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "/music/blue.mp3")
    assert locations(playlists(path).tracks()) == ["/music/blue.mp3"]


def test_a_file_named_by_a_uri_is_read_from_its_path(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "file:///music/so%20what.mp3")
    assert locations(playlists(path).tracks()) == ["/music/so what.mp3"]


def test_a_file_without_a_title_is_named_after_itself(tmp_path: Path) -> None:
    assert only(playlists(written(tmp_path / "jazz.m3u", "miles/blue.mp3")).tracks()).title == "blue.mp3"


def test_a_file_keeps_the_title_the_playlist_gives_it(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "#EXTINF:3,Miles Davis - Blue\nblue.mp3")
    assert only(playlists(path).tracks()).title == "Miles Davis - Blue"


def test_an_address_is_a_live_track_that_shows_neither_its_user_nor_its_query(tmp_path: Path) -> None:
    location = "https://user:secret@icecast.example.org/radio?token=abc"
    shown = "icecast.example.org/radio"
    assert only(playlists(written(tmp_path / "radio.pls", f"File1={location}")).tracks()) == Track(
        title=shown, artist=None, address=Address(location=location, shown=shown), live=True, timeout=3.0
    )


def test_a_playlist_in_utf_8_with_a_mark_is_read(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "été.mp3", "utf-8-sig")
    assert only(playlists(path).tracks()).title == "été.mp3"


def test_a_playlist_in_latin_1_is_read(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "été.mp3", "latin-1")
    assert only(playlists(path).tracks()).title == "été.mp3"


def test_the_playlists_of_a_folder_are_read_one_after_the_other(tmp_path: Path) -> None:
    _ = (written(tmp_path / "b.m3u", "b.mp3"), written(tmp_path / "a.pls", "File1=a.mp3"))
    _ = (written(tmp_path / "c.txt", "c.mp3"), written(tmp_path / "d.m3u" / "e.txt", "d.mp3"))
    assert locations(playlists(tmp_path).tracks()) == [str(tmp_path / "a.mp3"), str(tmp_path / "b.mp3")]


def test_a_playlist_of_a_folder_is_found_by_its_name(tmp_path: Path) -> None:
    _ = (written(tmp_path / "Jazz.m3u", "a.mp3"), written(tmp_path / "Rock.m3u", "b.mp3"))
    assert locations(playlists(tmp_path).find("jazz")) == [str(tmp_path / "a.mp3")]


def test_a_playlist_is_found_by_its_path(tmp_path: Path) -> None:
    path = written(tmp_path / "Jazz.m3u", "a.mp3")
    assert locations(playlists(tmp_path).find(str(path))) == [str(tmp_path / "a.mp3")]


def test_a_name_that_several_playlists_bear_is_ambiguous(tmp_path: Path) -> None:
    _ = (written(tmp_path / "Jazz.m3u", "a.mp3"), written(tmp_path / "jazz.pls", "File1=b.mp3"))
    assert playlists(tmp_path).find("jazz") == AudioAmbiguous(names=("Jazz.m3u", "jazz.pls"))


def test_a_name_that_no_playlist_bears_is_refused(tmp_path: Path) -> None:
    _ = written(tmp_path / "Jazz.m3u", "a.mp3")
    assert playlists(tmp_path).find("rock") == AudioRefused(reason="nothing is named rock")


def test_a_missing_playlist_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "jazz.m3u"
    assert playlists(path).tracks() == AudioRefused(reason=f"{path} cannot be read: No such file or directory")


def test_a_file_that_is_not_a_playlist_is_refused(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.txt", "a.mp3")
    assert playlists(path).tracks() == AudioRefused(
        reason=f"{path} is neither a playlist, M3U or PLS, nor a folder of them"
    )


def test_a_playlist_that_holds_nothing_is_refused(tmp_path: Path) -> None:
    path = written(tmp_path / "jazz.m3u", "#EXTM3U\n")
    assert playlists(path).tracks() == AudioRefused(reason=f"{path} holds nothing to play")
