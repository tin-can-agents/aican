from aican_speech_openai.settings import OpenAISettings


def test_every_setting_of_the_adapter_has_a_description() -> None:
    assert [name for name, field in OpenAISettings.model_fields.items() if not field.description] == []


def test_the_adapter_speaks_to_a_local_voxtral_by_default() -> None:
    settings = OpenAISettings()
    assert (settings.url, settings.model, settings.health) == (
        "http://127.0.0.1:8123",
        "mistralai/Voxtral-4B-TTS-2603",
        "/health",
    )
