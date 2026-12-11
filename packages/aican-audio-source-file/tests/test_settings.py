from aican_audio_source_file.settings import DEFAULT_TRACK, FileSettings


def test_the_track_shipped_is_the_default() -> None:
    assert FileSettings.model_validate({}).path == DEFAULT_TRACK


def test_the_track_shipped_is_there() -> None:
    assert DEFAULT_TRACK.is_file()


def test_the_schema_gives_no_path_of_this_machine() -> None:
    assert str(DEFAULT_TRACK) not in str(FileSettings.model_json_schema())
