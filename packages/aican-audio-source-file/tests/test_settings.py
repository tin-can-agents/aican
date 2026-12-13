from aican_audio_source_file.settings import FileSettings


def test_a_path_is_required() -> None:
    assert FileSettings.model_json_schema()["required"] == ["path"]
