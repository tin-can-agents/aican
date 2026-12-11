from aican.configuration.settings import Settings
from aican.configuration.telemetry import run_attributes

SMART_TURN: dict[str, object] = {
    "adapter": "smart_turn",
    "settle": 1.5,
    "silence": 0.7,
    "rules": [{"silence": 0.5, "turn_probability": 0.9}],
}


HEARING: dict[str, str | float | bool] = {"aican.hearing.smart_turn": True, "aican.whisper.model": "large-v3"}

SPEECH = {
    "aican.speech.model": "mistralai/Voxtral-4B-TTS-2603",
    "aican.speech.voice": "fr_female",
    "aican.speech.pace": "atempo",
}


ASSISTANT = {"aican.claude.model": "sonnet", "aican.claude.subagent_model": "default"}


def settings(end_of_turn: dict[str, object] = SMART_TURN) -> Settings:
    return Settings.model_validate(
        {
            "language": "fr",
            "transport": {
                "adapter": "mumble",
                "mumble": {
                    "host": "voice.example.org",
                    "password": "secret",
                    "server_certificate": "/etc/aican/server.pem",
                },
            },
            "end_of_turn": end_of_turn,
            "post_processing": {"speed": 1.2},
        }
    )


def test_the_run_is_described_by_the_settings_that_shape_a_turn_and_what_the_adapters_say() -> None:
    assert run_attributes(settings(), hearing=HEARING, speech=SPEECH, assistant=ASSISTANT) == {
        "aican.language": "fr",
        "aican.hearing.silence": 0.7,
        "aican.hearing.settle": 1.5,
        "aican.hearing.rules": '[{"silence": 0.5, "turn_probability": 0.9, "complete_text": false}]',
        "aican.hearing.combine": "first_wins",
        "aican.hearing.smart_turn": True,
        "aican.whisper.model": "large-v3",
        "aican.speech.model": "mistralai/Voxtral-4B-TTS-2603",
        "aican.speech.voice": "fr_female",
        "aican.speech.speed": 1.2,
        "aican.speech.pace": "atempo",
        "aican.claude.model": "sonnet",
        "aican.claude.subagent_model": "default",
    }
