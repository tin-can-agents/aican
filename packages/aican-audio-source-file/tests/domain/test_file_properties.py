from aican_audio_source_file.domain.file import AudioFile
from hypothesis import given
from hypothesis import strategies as st


@given(st.text())
def test_a_file_is_always_found_by_its_path(path: str) -> None:
    assert AudioFile(path=path).find(path) == AudioFile(path=path).tracks()


@given(st.text())
def test_the_title_of_a_file_is_the_end_of_its_path(path: str) -> None:
    (track,) = AudioFile(path=path).tracks()
    assert path.endswith(track.title)
    assert "/" not in track.title
