from pathlib import Path

from aican_audio_source.audio import AudioAmbiguous, AudioRefused, Tracks
from aican_audio_source.ports import AudioSource
from aican_audio_source_folder.implementation.disk.folder import AudioFolder


def written(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_bytes(b"")
    return path


def folder(tmp_path: Path) -> Path:
    return tmp_path / "clips"


def other_folder(tmp_path: Path) -> Path:
    return tmp_path / "music"


def source(directory: Path) -> AudioSource:
    return sources(directory)


def sources(*directories: Path) -> AudioSource:
    return AudioFolder(directories=directories, subfolders=True)


def given(found: Tracks | AudioRefused | AudioAmbiguous) -> Tracks:
    assert isinstance(found, tuple)
    return found


def refusal(path: Path | str, directory: Path) -> Tracks | AudioRefused | AudioAmbiguous:
    return source(directory).find(str(path))


def audio_refusal(found: Tracks | AudioRefused | AudioAmbiguous) -> AudioRefused:
    assert isinstance(found, AudioRefused)
    return found


def test_a_file_in_the_folder_is_found_by_its_name(tmp_path: Path) -> None:
    clip = written(folder(tmp_path) / "sample.wav")
    assert names(source(folder(tmp_path)).find(str(clip))) == ["sample.wav"]


def test_a_file_found_is_read_from_its_resolved_path(tmp_path: Path) -> None:
    clip = written(folder(tmp_path) / "sample.wav")
    found = given(source(folder(tmp_path)).find(str(folder(tmp_path) / "sub" / ".." / "sample.wav")))
    assert [track.address.location for track in found] == [str(clip.resolve())]


def test_a_file_in_any_of_the_folders_is_found(tmp_path: Path) -> None:
    clip = written(other_folder(tmp_path) / "song.wav")
    assert names(sources(folder(tmp_path), other_folder(tmp_path)).find(str(clip))) == ["song.wav"]


def test_a_file_in_a_folder_that_is_a_link_to_another_folder_is_found(tmp_path: Path) -> None:
    clip = written(tmp_path / "library" / "song.wav")
    folder(tmp_path).symlink_to(clip.parent)
    assert names(source(folder(tmp_path)).find(str(folder(tmp_path) / "song.wav"))) == ["song.wav"]


def test_a_file_in_a_subfolder_is_found(tmp_path: Path) -> None:
    clip = written(folder(tmp_path) / "comparison" / "sample.wav")
    assert names(source(folder(tmp_path)).find(str(clip))) == ["sample.wav"]


def test_a_file_with_an_upper_case_suffix_is_found(tmp_path: Path) -> None:
    clip = written(folder(tmp_path) / "SAMPLE.WAV")
    assert names(source(folder(tmp_path)).find(str(clip))) == ["SAMPLE.WAV"]


def test_a_file_outside_the_folder_is_refused(tmp_path: Path) -> None:
    clip = written(tmp_path / "elsewhere" / "sample.wav")
    assert refusal(clip, folder(tmp_path)) == AudioRefused(
        reason=f"{clip} is outside {folder(tmp_path)}, where the audio must be"
    )


def test_a_file_outside_every_folder_is_refused_with_the_folders_listed(tmp_path: Path) -> None:
    clip = written(tmp_path / "elsewhere" / "sample.wav")
    assert sources(folder(tmp_path), other_folder(tmp_path)).find(str(clip)) == AudioRefused(
        reason=f"{clip} is outside {folder(tmp_path)}, {other_folder(tmp_path)}, where the audio must be"
    )


def test_a_path_climbing_out_of_the_folder_is_refused(tmp_path: Path) -> None:
    _ = written(tmp_path / "sample.wav")
    climbing = folder(tmp_path) / ".." / "sample.wav"
    folder(tmp_path).mkdir()
    assert refusal(climbing, folder(tmp_path)) == AudioRefused(
        reason=f"{climbing} is outside {folder(tmp_path)}, where the audio must be"
    )


def test_a_link_in_the_folder_to_a_file_outside_is_refused(tmp_path: Path) -> None:
    outside = written(tmp_path / "sample.wav")
    link = folder(tmp_path) / "link.wav"
    folder(tmp_path).mkdir()
    link.symlink_to(outside)
    assert refusal(link, folder(tmp_path)) == AudioRefused(
        reason=f"{link} is outside {folder(tmp_path)}, where the audio must be"
    )


def test_a_file_without_an_audio_suffix_is_refused(tmp_path: Path) -> None:
    clip = written(folder(tmp_path) / "sample.txt")
    assert audio_refusal(refusal(clip, folder(tmp_path))).reason.startswith(
        f"{clip} is not an audio file: its name must end with .aac, "
    )


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    clip = folder(tmp_path) / "missing.wav"
    assert refusal(clip, folder(tmp_path)) == AudioRefused(reason=f"{clip} is not a file")


def tracks(directory: Path, *names: str) -> Path:
    for name in names:
        _ = written(directory / name)
    return directory


def names(found: Tracks | AudioRefused | AudioAmbiguous) -> list[str]:
    return [track.title for track in given(found)]


def test_the_tracks_of_a_folder_are_in_the_order_of_their_paths(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "b.wav", "a.wav", "a/c.wav")
    assert names(source(directory).tracks()) == ["c.wav", "a.wav", "b.wav"]


def test_the_tracks_of_subfolders_are_read_and_other_files_are_not(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "a.wav", "jazz/b.FLAC", "notes.txt")
    assert names(source(directory).tracks()) == ["a.wav", "b.FLAC"]


def test_the_tracks_of_subfolders_are_left_out_when_asked(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "a.wav", "jazz/b.wav")
    assert names(AudioFolder(directories=(directory,), subfolders=False).tracks()) == ["a.wav"]


def test_the_tracks_of_every_folder_are_read_folder_after_folder(tmp_path: Path) -> None:
    first, second = tracks(folder(tmp_path), "b.wav"), tracks(other_folder(tmp_path), "a.wav")
    assert names(sources(first, second).tracks()) == ["b.wav", "a.wav"]


def test_a_track_is_read_from_its_path(tmp_path: Path) -> None:
    track = written(folder(tmp_path) / "a.wav")
    assert [each.address.location for each in given(source(folder(tmp_path)).tracks())] == [str(track)]


def test_a_folder_named_like_a_track_is_not_one(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "a.wav", "b.wav/c.txt")
    assert names(source(directory).tracks()) == ["a.wav"]


def test_a_folder_without_a_track_is_refused(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "notes.txt")
    assert source(directory).tracks() == AudioRefused(reason=f"{directory} holds no audio file")


def test_folders_without_a_track_are_refused_with_the_folders_listed(tmp_path: Path) -> None:
    first, second = tracks(folder(tmp_path), "notes.txt"), tracks(other_folder(tmp_path), "notes.txt")
    assert sources(first, second).tracks() == AudioRefused(reason=f"{first}, {second} holds no audio file")


def test_a_subfolder_is_found_by_its_name_with_every_file_below_it(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "Été/a.wav", "Été/live/b.wav", "c.wav")
    assert names(source(directory).find("ete")) == ["a.wav", "b.wav"]


def test_a_file_is_found_by_its_name_alone(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "jazz/So What.wav")
    assert names(source(directory).find("so what")) == ["So What.wav"]


def test_a_name_borne_twice_is_ambiguous(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "a/live/1.wav", "b/live/2.wav")
    assert source(directory).find("live") == AudioAmbiguous(names=("a/live", "b/live"))


def test_a_name_that_nothing_bears_is_refused(tmp_path: Path) -> None:
    directory = tracks(folder(tmp_path), "a.wav")
    assert source(directory).find("rock") == AudioRefused(reason="nothing is named rock")
