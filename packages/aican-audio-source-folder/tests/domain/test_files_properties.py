from aican_audio_source_folder.domain.files import AudioFile, nameable
from hypothesis import given
from hypothesis import strategies as st

files = st.lists(
    st.builds(
        AudioFile,
        directory=st.sampled_from(["/music", "/clips"]),
        parts=st.lists(st.sampled_from(["a", "b", "c.mp3"]), min_size=1, max_size=4).map(tuple),
    ),
    unique=True,
).map(tuple)


@given(files)
def test_every_file_can_be_named(each: tuple[AudioFile, ...]) -> None:
    assert {file for name in nameable(each) for file in name.what} == set(each)


@given(files)
def test_what_is_named_is_never_empty(each: tuple[AudioFile, ...]) -> None:
    assert all(name.what for name in nameable(each))
