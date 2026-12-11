from aican_audio_source_stream.settings import StreamSettings


def test_a_stream_is_named_after_its_host_and_path_alone() -> None:
    url = "https://listener:secret@icecast.example.org/radio.mp3?token=abc"
    assert StreamSettings.model_validate({"url": url}).name == "icecast.example.org/radio.mp3"
