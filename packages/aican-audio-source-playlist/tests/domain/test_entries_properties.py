from aican_audio_source_playlist.domain.entries import SUFFIXES, entries
from hypothesis import given
from hypothesis import strategies as st

names = st.lists(st.from_regex(r"[a-z0-9]{1,8}\.mp3", fullmatch=True))


@given(st.sampled_from(SUFFIXES), st.text())
def test_any_text_gives_entries_with_a_location(suffix: str, text: str) -> None:
    assert all(entry.location for entry in entries(suffix, text))


@given(names)
def test_an_m3u_keeps_every_file_in_order(each: list[str]) -> None:
    assert [entry.location for entry in entries(".m3u", "\n".join(each))] == each


@given(names)
def test_a_pls_keeps_every_file_in_order(each: list[str]) -> None:
    text = "\n".join(f"File{number}={name}" for number, name in enumerate(each, 1))
    assert [entry.location for entry in entries(".pls", text)] == each
