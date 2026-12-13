from aican_audio_source_playlist.settings import DEFAULT_PLAYLIST, PlaylistSettings


def test_the_playlist_shipped_is_the_default() -> None:
    assert PlaylistSettings.model_validate({}).path == DEFAULT_PLAYLIST


def test_the_playlist_shipped_is_there() -> None:
    assert DEFAULT_PLAYLIST.is_file()


def test_the_schema_gives_no_path_of_this_machine() -> None:
    assert str(DEFAULT_PLAYLIST) not in str(PlaylistSettings.model_json_schema())
