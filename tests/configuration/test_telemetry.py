from aican.configuration.settings import Settings
from aican.configuration.telemetry import run_attributes

SMART_TURN: dict[str, object] = {
    "adapter": "smart_turn",
    "settle": 1.5,
    "silence": 0.7,
}


HEARING: dict[str, str | float | bool] = {"aican.hearing.smart_turn": True, "aican.whisper.model": "large-v3"}

SPEECH = {
    "aican.speech.model": "mistralai/Voxtral-4B-TTS-2603",
    "aican.speech.voice": "fr_female",
    "aican.speech.pace": "atempo",
}


def settings(claude: dict[str, str], end_of_turn: dict[str, object] = SMART_TURN) -> Settings:
    return Settings.model_validate(
        {
            "assistant": {"claude_code": claude},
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
    claude = {"model": "sonnet", "subagent_model": "claude-opus-5-5"}
    assert run_attributes(settings(claude), hearing=HEARING, speech=SPEECH) == {
        "aican.language": "fr",
        "aican.hearing.silence": 0.7,
        "aican.hearing.settle": 1.5,
        "aican.hearing.smart_turn": True,
        "aican.whisper.model": "large-v3",
        "aican.speech.model": "mistralai/Voxtral-4B-TTS-2603",
        "aican.speech.voice": "fr_female",
        "aican.speech.speed": 1.2,
        "aican.speech.pace": "atempo",
        "aican.claude.model": "sonnet",
        "aican.claude.subagent_model": "claude-opus-5-5",
    }


def test_a_run_on_claude_codes_own_models_names_them_default() -> None:
    attributes = run_attributes(settings({}), hearing=HEARING, speech=SPEECH)
    assert (attributes["aican.claude.model"], attributes["aican.claude.subagent_model"]) == (
        "default",
        "default",
    )
