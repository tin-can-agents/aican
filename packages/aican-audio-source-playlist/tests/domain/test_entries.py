import pytest
from aican_audio_source_playlist.domain.entries import SUFFIXES, Entry, entries, is_playlist

M3U = """#EXTM3U
#PLAYLIST:Jazz

#EXTINF:562 tvg-id="x",Miles Davis - So What
jazz/so what.flac
#EXTINF:-1,Radio
https://icecast.example.org/radio
  blue.mp3
"""
PLS = """[playlist]
NumberOfEntries=3
file2=/music/blue.mp3
File1 = http://icecast.example.org/radio
Title1=Radio
Length1=-1
Title2=Blue
Length2=327
File10=last.ogg
Version=2
"""


def entry(location: str, title: str | None = None, seconds: int = 0) -> Entry:
    return Entry(location=location, title=title, seconds=seconds)


def test_an_m3u_gives_its_entries_in_order_with_their_titles() -> None:
    assert entries(".m3u", M3U) == (
        entry("jazz/so what.flac", "Miles Davis - So What", 562),
        entry("https://icecast.example.org/radio", "Radio"),
        entry("blue.mp3"),
    )


def test_a_pls_gives_its_entries_in_the_order_of_their_numbers() -> None:
    assert entries(".pls", PLS) == (
        entry("http://icecast.example.org/radio", "Radio"),
        entry("/music/blue.mp3", "Blue", 327),
        entry("last.ogg"),
    )


def test_an_m3u8_is_read_as_an_m3u() -> None:
    assert entries(".M3U8", "a.mp3") == (entry("a.mp3"),)


def test_a_comment_between_the_title_and_its_file_leaves_the_title() -> None:
    assert entries(".m3u", "#extinf: 3, Blue\n#EXTGRP:x\nblue.mp3") == (entry("blue.mp3", "Blue", 3),)


def test_a_title_left_empty_is_none() -> None:
    assert entries(".m3u", "#EXTINF:3,\nblue.mp3") == (entry("blue.mp3", None, 3),)


def test_a_pls_title_left_empty_is_none() -> None:
    assert entries(".pls", "File1=a.mp3\nTitle1=") == (entry("a.mp3"),)


@pytest.mark.parametrize("location", ["rtsp://example.org/a", "concat:/etc/passwd", "ftp://example.org/a.mp3"])
def test_an_entry_of_another_scheme_is_left_out(location: str) -> None:
    assert entries(".m3u", location) == ()


def test_an_entry_without_a_file_is_left_out() -> None:
    assert entries(".pls", "File1=\nFile2=a.mp3") == (entry("a.mp3"),)


@pytest.mark.parametrize("location", ["file:///a.mp3", "FILE:/a.mp3", "/a.mp3", "a:b.mp3", "HTTP://example.org/a"])
def test_a_file_or_an_http_address_is_kept(location: str) -> None:
    assert entries(".m3u", location) == (entry(location),)


@pytest.mark.parametrize("suffix", [".m3u", ".m3u8", ".pls", ".PLS"])
def test_a_playlist_is_known_by_its_suffix(suffix: str) -> None:
    assert is_playlist(suffix)


def test_another_suffix_is_not_that_of_a_playlist() -> None:
    assert not is_playlist(".mp3")


def test_the_suffixes_of_the_playlists_are_listed() -> None:
    assert SUFFIXES == (".m3u", ".m3u8", ".pls")


def test_an_address_without_a_length_is_live() -> None:
    assert entry("https://icecast.example.org/radio").live


def test_an_address_with_a_length_is_not_live() -> None:
    assert not entry("https://example.org/a.mp3", seconds=1).live


def test_a_file_is_never_live() -> None:
    assert not entry("a.mp3").live
