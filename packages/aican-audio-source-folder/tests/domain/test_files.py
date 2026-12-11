import pytest
from aican_audio_source.naming import Named
from aican_audio_source_folder.domain.files import AudioFile, is_audio, nameable


def file(*parts: str, directory: str = "/music") -> AudioFile:
    return AudioFile(directory=directory, parts=parts)


BLUE = file("jazz", "miles", "blue.in.green.mp3")
WHAT = file("jazz", "so what.mp3")
HOLD = file("hold.ogg")
OTHER = file("jazz", "other.mp3", directory="/clips")


def test_a_file_is_at_its_parts_inside_its_directory() -> None:
    assert (BLUE.path, BLUE.name) == ("/music/jazz/miles/blue.in.green.mp3", "blue.in.green.mp3")


@pytest.mark.parametrize("suffix", ["aac", "flac", "m4a", "mp3", "ogg", "opus", "wav", "WAV"])
def test_a_file_with_an_audio_suffix_is_audio(suffix: str) -> None:
    assert is_audio(f"song.{suffix}")


def test_another_file_is_not_audio() -> None:
    assert not is_audio("cover.jpg")


def test_a_file_at_the_top_is_named_without_its_suffix() -> None:
    assert nameable((HOLD,)) == (Named(name="hold", full="hold.ogg", what=(HOLD,)),)


def test_a_file_keeps_the_dots_of_its_name() -> None:
    assert nameable((BLUE,))[-1].name == "blue.in.green"


def test_each_folder_on_the_way_is_named_once_with_every_file_below_it() -> None:
    assert nameable((BLUE, WHAT, HOLD))[:2] == (
        Named(name="jazz", full="jazz", what=(BLUE, WHAT)),
        Named(name="miles", full="jazz/miles", what=(BLUE,)),
    )


def test_a_file_in_a_folder_is_named_after_the_folders_on_the_way() -> None:
    assert [each.full for each in nameable((BLUE, WHAT))][2:] == ["jazz/miles/blue.in.green.mp3", "jazz/so what.mp3"]


def test_the_same_folder_of_two_directories_holds_the_files_of_its_own() -> None:
    assert [each.what for each in nameable((WHAT, OTHER))][:2] == [(WHAT,), (OTHER,)]


def test_a_file_named_like_a_folder_is_not_inside_it() -> None:
    assert nameable((file("a.mp3"), file("a.mp3", "b.mp3")))[0].what == (file("a.mp3", "b.mp3"),)
