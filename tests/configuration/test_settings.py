import json
from importlib.resources import files
from pathlib import Path
from typing import cast

import pytest
from aican_testing.conformance import DRAIN_AFTER
from aican_tool_sound.entries import Entry
from aican_tool_sound.settings import SCHEMA as TOOL_SOUND_SCHEMA
from platformdirs import user_cache_path, user_data_path, user_runtime_path, user_state_path
from pydantic import JsonValue, ValidationError

from aican.configuration.sections import load_settings
from aican.configuration.settings import (
    LANGUAGES,
    AcknowledgementSettings,
    CommandSheetsSettings,
    DuckingSettings,
    InputProcessingSettings,
    LocalControlSettings,
    OrderSettings,
    RecordingSettings,
    Settings,
    ToolCallsSettings,
    ToolSettings,
    ToolSoundSettings,
    TransportSettings,
    VoiceActivitySettings,
    VoiceChannelSettings,
    default_config_file,
    unit_file,
)

FROM_THE_ENVIRONMENT = "from-the-environment"

TRANSPORT = """
[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""

MINIMAL = '[assistant.acp]\ncommand = "agent"\n' + TRANSPORT

JSON_TRANSPORT = json.dumps(
    {"adapter": "mumble", "mumble": {"host": "env.example.org", "password": "p", "server_certificate": "/s.pem"}}
)

SMART_TURN = (
    MINIMAL
    + """
[end_of_turn]
adapter = "smart_turn"
"""
)


HOLD_MUSIC_FILE = """
[hold_music]
adapter = "file"

[hold_music.file]
path = "/music/hold.mp3"
"""

STARTUP_MUSIC_FILE = """
[hold_music.startup]
adapter = "file"

[hold_music.startup.file]
path = "/music/startup.ogg"
"""

HOLD_MUSIC_FOLDER = """
[hold_music]
adapter = "folder"

[hold_music.folder]
directories = ["/music"]
"""

EXAMPLE = Path(__file__).parents[2] / "config.example.toml"


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL, encoding="utf-8")
    return path


def mumble_of(settings: Settings) -> dict[str, object]:
    return cast("dict[str, object]", settings.transport.tables()["mumble"])


def test_english_is_the_default_language(config_file: Path) -> None:
    assert load_settings(config_file).language == "en"


def test_the_transport_adapter_comes_from_the_config_file(config_file: Path) -> None:
    assert load_settings(config_file).transport.adapter == "mumble"


def test_the_settings_of_the_transport_adapter_come_from_the_config_file(config_file: Path) -> None:
    assert mumble_of(load_settings(config_file))["host"] == "voice.example.org"


def in_the_transport_table(text: str) -> str:
    certificate = 'server_certificate = "/etc/aican/server.pem"'
    return MINIMAL.replace(certificate, f"{certificate}\n{text}")


def test_the_people_listened_to_are_nobody_in_particular_by_default(config_file: Path) -> None:
    assert load_settings(config_file).transport.chosen_table().listened == frozenset()


def test_the_people_listened_to_come_from_the_table_of_the_transport(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(in_the_transport_table('listened = ["abc"]'), encoding="utf-8")
    assert load_settings(path).transport.chosen_table().listened == frozenset({"abc"})


def test_the_people_listened_to_outside_the_table_of_the_transport_stop_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL.replace('adapter = "mumble"', 'adapter = "mumble"\nlistened = ["abc"]'), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match=r"\[transport\]\n  listened: not a section of the adapter chosen"):
        _ = load_settings(path)


def test_the_reference_comes_half_a_second_after_it_was_played_by_default(config_file: Path) -> None:
    assert load_settings(config_file).transport.chosen_table().reference_delay == 0.5


def test_the_delay_of_the_reference_comes_from_the_table_of_the_transport(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(in_the_transport_table("reference_delay = 0.45"), encoding="utf-8")
    assert load_settings(path).transport.chosen_table().reference_delay == 0.45


def test_a_negative_reference_delay_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(in_the_transport_table("reference_delay = -0.01"), encoding="utf-8")
    with pytest.raises(SystemExit, match=r"\[transport\]\n  mumble\.reference_delay"):
        _ = load_settings(path)


def test_the_delay_of_the_reference_under_the_input_processing_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"\[input_processing\]\n  reference_delay: not a section of the adapter"):
        _ = input_processing_of(tmp_path, "reference_delay = 0.45\n")


def test_without_a_list_the_transport_chosen_is_the_only_one_allowed(config_file: Path) -> None:
    assert load_settings(config_file).transport.allowed == ("mumble",)


def test_the_transports_allowed_come_from_the_config_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL.replace('adapter = "mumble"', 'adapter = "mumble"\nallowed = ["mumble", "loopback"]'), encoding="utf-8"
    )
    assert load_settings(path).transport.allowed == ("mumble", "loopback")


def test_a_transport_chosen_outside_those_allowed_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL.replace('adapter = "mumble"', 'adapter = "mumble"\nallowed = ["loopback"]'), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="mumble is not among the transports allowed"):
        _ = load_settings(path)


def test_a_transport_that_is_not_a_table_is_refused() -> None:
    with pytest.raises(ValidationError, match="valid dictionary"):
        _ = TransportSettings.model_validate("mumble")


def test_no_capability_is_distrusted_by_default(config_file: Path) -> None:
    assert load_settings(config_file).transport.distrusted == frozenset()


def test_a_capability_can_be_distrusted(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL.replace('adapter = "mumble"', 'adapter = "mumble"\ndistrusted = ["cancels_echo"]'), encoding="utf-8"
    )
    assert load_settings(path).transport.distrusted == frozenset({"cancels_echo"})


def test_a_capability_that_does_not_exist_cannot_be_distrusted(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL.replace('adapter = "mumble"', 'adapter = "mumble"\ndistrusted = ["sings"]'), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="sings"):
        _ = load_settings(path)


def test_the_settings_of_the_transport_adapter_are_hidden_when_printed(config_file: Path) -> None:
    assert "secret" not in repr(load_settings(config_file))


def test_an_environment_variable_overrides_the_config_file(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_LANGUAGE", "fr")
    assert load_settings(config_file).language == "fr"


def test_a_nested_environment_variable_overrides_the_config_file(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__MUMBLE__HOST", "other.example.org")
    assert mumble_of(load_settings(config_file))["host"] == "other.example.org"


def test_an_adapters_secret_is_read_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__MUMBLE__PASSWORD", FROM_THE_ENVIRONMENT)
    assert mumble_of(load_settings(config_file))["password"] == FROM_THE_ENVIRONMENT


def test_an_unknown_transport_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL.replace("mumble", "discord"), encoding="utf-8")
    with pytest.raises(SystemExit, match="adapter"):
        _ = load_settings(path)


def test_the_settings_of_an_adapter_not_chosen_stop_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[transport.discord]\ntoken = "secret"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="discord"):
        _ = load_settings(path)


def test_acp_is_the_assistant_by_default(config_file: Path) -> None:
    assert load_settings(config_file).assistant.adapter == "acp"


def test_the_default_assistant_without_its_command_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(TRANSPORT, encoding="utf-8")
    with pytest.raises(SystemExit, match=r"acp\.command: Field required"):
        _ = load_settings(path)


def test_an_unknown_key_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + 'mystery = "value"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="mystery"):
        _ = load_settings(path)


def test_a_missing_server_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit, match="transport"):
        _ = load_settings(path)


def test_a_missing_config_file_falls_back_to_the_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "AICAN_TRANSPORT",
        JSON_TRANSPORT,
    )
    monkeypatch.setenv("AICAN_ASSISTANT__ACP__COMMAND", "agent")
    assert mumble_of(load_settings(tmp_path / "absent.toml"))["host"] == "env.example.org"


def test_faster_whisper_recognizes_the_speech_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_recognition.adapter == "faster_whisper"


def test_the_speech_recognition_settings_come_from_its_adapters_table(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[speech_recognition.faster_whisper]\nmodel = "large-v3"\n', encoding="utf-8")
    assert load_settings(path).speech_recognition.tables() == {"faster_whisper": {"model": "large-v3"}}


def test_a_speech_recognition_setting_the_adapter_does_not_know_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[speech_recognition.faster_whisper]\nbeam = 5\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"faster_whisper\.beam"):
        _ = load_settings(path)


def test_an_openai_compatible_server_synthesizes_the_speech_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_synthesis.adapter == "openai"


def test_the_clips_are_kept_in_the_cache_of_the_user_by_default(config_file: Path) -> None:
    assert load_settings(config_file).speech_synthesis.cache_directory == user_cache_path("aican")


def test_the_cache_directory_comes_from_the_speech_synthesis_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[speech_synthesis]\ncache_directory = "/var/cache/aican"\n', encoding="utf-8")
    assert load_settings(path).speech_synthesis.cache_directory == Path("/var/cache/aican")


def test_the_former_cache_directory_says_where_it_went(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text('cache_directory = "/var/cache/aican"\n' + MINIMAL, encoding="utf-8")
    with pytest.raises(SystemExit, match=r"cache_directory moved to speech_synthesis\.cache_directory"):
        _ = load_settings(path)


def test_the_settings_of_the_speech_adapter_stay_in_its_table(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[speech_synthesis.openai]\ntimeout = 30.0\n", encoding="utf-8")
    assert load_settings(path).speech_synthesis.tables() == {"openai": {"timeout": 30.0}}


def test_the_former_gain_of_the_speech_synthesis_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[speech_synthesis]\ngain = 3.0\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"speech_synthesis\.gain became channels\.voice\.gain"):
        _ = load_settings(path)


def test_the_voice_goes_through_the_effects_of_ffmpeg_by_default(config_file: Path) -> None:
    assert load_settings(config_file).channels.voice.effects.adapter == "ffmpeg"


def test_the_loudness_of_the_voice_is_normalized_by_default(config_file: Path) -> None:
    assert load_settings(config_file).channels.voice.effects.tables() == {"ffmpeg": {"chain": [{"effect": "loudness"}]}}


def test_a_gain_given_to_the_channel_of_the_voice_leaves_its_loudness_normalized(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[channels.voice]\ngain = 2.0\n", encoding="utf-8")
    assert load_settings(path).channels.voice.effects.tables() == {"ffmpeg": {"chain": [{"effect": "loudness"}]}}


def test_the_effects_of_the_voice_come_from_the_table_of_their_adapter(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    chain = '[[channels.voice.effects.ffmpeg.chain]]\neffect = "speed"\nfactor = 1.2\n'
    _ = path.write_text(MINIMAL + chain, encoding="utf-8")
    assert load_settings(path).channels.voice.effects.tables() == {
        "ffmpeg": {"chain": [{"effect": "speed", "factor": 1.2}]}
    }


def test_an_effect_the_adapter_does_not_know_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[[channels.voice.effects.ffmpeg.chain]]\neffect = "echo"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match=r"voice\.effects\.ffmpeg\.chain\.0"):
        _ = load_settings(path)


@pytest.mark.parametrize("channel", ["alarm", "notification", "clip", "programs", "hold_music"])
def test_an_effect_any_channel_does_not_know_stops_the_start(tmp_path: Path, channel: str) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + f'[[channels.{channel}.effects.ffmpeg.chain]]\neffect = "echo"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match=rf"{channel}\.effects\.ffmpeg\.chain\.0"):
        _ = load_settings(path)


def test_the_former_post_processing_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[post_processing]\nspeed = 1.2\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"\[channels\.voice\.effects\.ffmpeg\]"):
        _ = load_settings(path)


def test_the_former_speed_of_the_speech_synthesis_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[speech_synthesis]\nspeed = 1.2\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"speech_synthesis\.speed became an effect"):
        _ = load_settings(path)


def test_opentelemetry_records_the_telemetry_by_default(config_file: Path) -> None:
    assert load_settings(config_file).telemetry.adapter == "opentelemetry"


def test_an_unknown_telemetry_adapter_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[telemetry]\nadapter = "statsd"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="adapter"):
        _ = load_settings(path)


def test_the_log_keeps_thirty_days_by_default(config_file: Path) -> None:
    assert load_settings(config_file).log_retention == 30


def telemetry_table_of(path: Path) -> object:
    return load_settings(path).telemetry.tables()["opentelemetry"]


def test_the_table_of_the_telemetry_is_handed_as_it_is(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[telemetry.opentelemetry]\nretention = "forever"\n', encoding="utf-8")
    assert telemetry_table_of(path) == {"retention": "forever"}


def test_a_telemetry_setting_its_adapter_refuses_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[telemetry.opentelemetry]\nretention = 0\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"opentelemetry\.retention"):
        _ = load_settings(path)


def test_no_retention_of_zero_days_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text("log_retention = 0\n" + MINIMAL, encoding="utf-8")
    with pytest.raises(SystemExit, match="log_retention"):
        _ = load_settings(path)


def test_a_retention_is_read_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TELEMETRY__OPENTELEMETRY__RETENTION", "90")
    assert telemetry_table_of(config_file) == {"retention": "90"}


def test_the_example_config_file_starts_the_bridge() -> None:
    assert mumble_of(load_settings(EXAMPLE))["host"] == "voice.example.org"


def test_the_unit_of_a_service_lies_among_those_of_the_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", "/home/someone/.config")
    assert unit_file("example.service") == Path("/home/someone/.config/systemd/user/example.service")


def test_the_default_config_file_is_named_after_the_bridge() -> None:
    assert default_config_file().parts[-2:] == ("aican", "config.toml")


def test_a_shortest_voice_longer_than_the_barge_in_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="shortest_voice"):
        _ = VoiceActivitySettings(shortest_voice=0.6, barge_in=0.5)


def test_a_shortest_voice_as_long_as_the_barge_in_is_accepted() -> None:
    assert VoiceActivitySettings(shortest_voice=0.5, barge_in=0.5).shortest_voice == 0.5


def test_by_default_a_voice_scored_within_a_fifth_of_a_second_counts_from_its_loudness() -> None:
    assert VoiceActivitySettings().voice_lag == 0.2


def test_silero_detects_the_voice_by_default(config_file: Path) -> None:
    assert load_settings(config_file).voice_activity.adapter == "silero"


def test_the_voice_thresholds_come_from_the_voice_activity_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity]\nvolume_threshold = 800.0\n", encoding="utf-8")
    assert load_settings(path).voice_activity.volume_threshold == 800.0


def test_the_voice_detectors_settings_come_from_its_adapters_table(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity.silero]\nvoice_probability = 0.7\n", encoding="utf-8")
    assert load_settings(path).voice_activity.tables() == {"silero": {"voice_probability": 0.7}}


def test_a_voice_probability_at_the_root_of_the_voice_activity_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity]\nvoice_probability = 0.7\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="voice_probability"):
        _ = load_settings(path)


def test_a_voice_detector_setting_the_adapter_does_not_know_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[voice_activity.silero]\nsensitivity = 3\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"silero\.sensitivity"):
        _ = load_settings(path)


def test_the_voice_thresholds_stay_in_the_voice_activity_section_beside_the_detector(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[voice_activity]\nvolume_threshold = 800.0\n[voice_activity.silero]\nhash = "sha256:00"\n',
        encoding="utf-8",
    )
    assert load_settings(path).voice_activity.volume_threshold == 800.0


def test_an_unknown_voice_detector_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[voice_activity]\nadapter = "webrtc"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="webrtc"):
        _ = load_settings(path)


def test_the_end_of_turn_model_is_off_by_default(config_file: Path) -> None:
    assert load_settings(config_file).end_of_turn.adapter == "silence"


def test_the_silence_ending_a_turn_comes_from_the_end_of_turn_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[end_of_turn]\nsilence = 1.0\n", encoding="utf-8")
    assert load_settings(path).end_of_turn.silence == 1.0


def test_the_settle_alone_ends_a_turn_by_default(config_file: Path) -> None:
    end_of_turn = load_settings(config_file).end_of_turn
    assert (end_of_turn.settle, end_of_turn.rules, end_of_turn.combine) == (1.2, (), "first_wins")


@pytest.mark.parametrize("rule", ["{}", "{ silence = -0.1 }", "{ silence = 1.0, turn_probability = 1.1 }"])
def test_a_rule_without_a_silence_or_out_of_bounds_stops_the_start(tmp_path: Path, rule: str) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + f"[end_of_turn]\nrules = [{rule}]\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="end_of_turn"):
        _ = load_settings(path)


def test_smart_turn_is_chosen_as_the_end_of_turns_adapter(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[end_of_turn]\nadapter = "smart_turn"\n', encoding="utf-8")
    assert load_settings(path).end_of_turn.adapter == "smart_turn"


def test_smart_turns_settings_come_from_its_own_table(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(SMART_TURN + "[end_of_turn.smart_turn]\nturn_threshold = 0.7\n", encoding="utf-8")
    assert load_settings(path).end_of_turn.tables() == {"smart_turn": {"turn_threshold": 0.7}}


def test_smart_turns_settings_without_smart_turn_chosen_stop_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[end_of_turn.smart_turn]\nturn_threshold = 0.7\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="smart_turn"):
        _ = load_settings(path)


def test_a_smart_turn_setting_the_adapter_does_not_know_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(SMART_TURN + "[end_of_turn.smart_turn]\nthreshold = 0.7\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"smart_turn\.threshold"):
        _ = load_settings(path)


def test_an_unknown_end_of_turn_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[end_of_turn]\nadapter = "vad"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="vad"):
        _ = load_settings(path)


def test_smart_turn_is_chosen_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_END_OF_TURN__ADAPTER", "smart_turn")
    assert load_settings(config_file).end_of_turn.adapter == "smart_turn"


def test_the_hold_music_is_played_from_a_playlist_by_default(config_file: Path) -> None:
    assert load_settings(config_file).hold_music.adapter == "playlist"


def test_the_hold_music_can_be_none(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[hold_music]\nadapter = "none"\n', encoding="utf-8")
    assert load_settings(path).hold_music.adapter == "none"


def test_no_startup_music_plays_by_default(config_file: Path) -> None:
    assert load_settings(config_file).hold_music.startup.adapter == "none"


def test_the_startup_music_comes_from_a_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + STARTUP_MUSIC_FILE, encoding="utf-8")
    startup = load_settings(path).hold_music.startup
    assert (startup.adapter, startup.tables()) == ("file", {"file": {"path": "/music/startup.ogg"}})


def test_the_hold_music_comes_from_a_file(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_FILE, encoding="utf-8")
    assert load_settings(path).hold_music.tables() == {"file": {"path": "/music/hold.mp3"}}


def test_the_hold_music_comes_from_a_folder(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_FOLDER, encoding="utf-8")
    assert load_settings(path).hold_music.tables() == {"folder": {"directories": ["/music"]}}


def test_the_hold_music_keeps_its_fades_beside_its_adapter(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[hold_music]\nfade_in = 2.0\n", encoding="utf-8")
    music = load_settings(path).hold_music
    assert (music.fade_in, music.fade_out, music.delay) == (2.0, 0.3, 0.0)


def test_a_negative_hold_music_delay_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[hold_music]\ndelay = -0.01\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"\[hold_music\]\n  hold_music\.delay"):
        _ = load_settings(path)


def test_the_former_volume_of_the_hold_music_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[hold_music]\nvolume = 0.5\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"hold_music\.volume moved to channels\.hold_music\.gain"):
        _ = load_settings(path)


def test_the_table_of_an_adapter_comes_from_the_environment_beside_the_file(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_HOLD_MUSIC__FILE__PATH", "/music/env.mp3")
    assert load_settings(config_file).hold_music.tables() == {"file": {"path": "/music/env.mp3"}}


def test_the_table_of_the_startup_music_comes_from_the_environment_too(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_HOLD_MUSIC__STARTUP__ADAPTER", "file")
    monkeypatch.setenv("AICAN_HOLD_MUSIC__STARTUP__FILE__PATH", "/music/env.ogg")
    assert load_settings(config_file).hold_music.startup.tables() == {"file": {"path": "/music/env.ogg"}}


def test_a_hold_music_secret_is_never_shown(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_HOLD_MUSIC__ADAPTER", "subsonic")
    monkeypatch.setenv("AICAN_HOLD_MUSIC__SUBSONIC__URL", "https://navidrome.example.org")
    monkeypatch.setenv("AICAN_HOLD_MUSIC__SUBSONIC__USER", "marc")
    monkeypatch.setenv("AICAN_HOLD_MUSIC__SUBSONIC__PASSWORD", "sesame")
    assert "sesame" not in repr(load_settings(config_file).hold_music)


def test_the_tables_of_several_sources_may_be_filled_at_once(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_FILE + '[hold_music.folder]\ndirectories = ["/music"]\n', encoding="utf-8")
    assert load_settings(path).hold_music.tables().keys() == {"file", "folder"}


def test_the_table_of_a_source_left_unused_is_checked_all_the_same(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + HOLD_MUSIC_FILE + "[hold_music.folder]\ndirectories = []\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"folder\.directories"):
        _ = load_settings(path)


def test_the_hold_music_is_shuffled_and_repeats_by_default(config_file: Path) -> None:
    music = load_settings(config_file).hold_music
    assert (music.mode, music.repeat) == ("shuffled", True)


def test_the_hold_music_can_be_read_in_order_once(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[hold_music]\nmode = "in_order"\nrepeat = false\n', encoding="utf-8")
    music = load_settings(path).hold_music
    assert (music.mode, music.repeat) == ("in_order", False)


def test_an_adapter_no_package_registers_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[hold_music]\nadapter = "no-such-source"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="no adapter named no-such-source is installed"):
        _ = load_settings(path)


def test_the_former_hold_music_source_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[hold_music.source]\nadapter = "none"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="no adapter named source is installed"):
        _ = load_settings(path)


def test_clips_are_played_from_the_state_directory_by_default(config_file: Path) -> None:
    source = load_settings(config_file).clips.source
    assert (source.adapter, source.tables()) == (
        "folder",
        {"folder": {"directories": [str(user_state_path("aican") / "clips")]}},
    )


def test_the_clips_directories_come_from_the_folders_table(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(
        MINIMAL + '[clips.source.folder]\ndirectories = ["/srv/clips", "/srv/music"]\n', encoding="utf-8"
    )
    assert load_settings(path).clips.source.tables() == {"folder": {"directories": ["/srv/clips", "/srv/music"]}}


def test_the_clips_adapter_can_be_another_audio_source(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[clips.source]\nadapter = "none"\n', encoding="utf-8")
    assert load_settings(path).clips.source.adapter == "none"


def test_the_former_volume_of_the_clips_says_what_replaced_it(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[clips]\nvolume = 0.5\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"clips\.volume moved to channels\.clip\.gain"):
        _ = load_settings(path)


def test_the_hold_music_plays_at_a_third_of_its_loudness_by_default(config_file: Path) -> None:
    assert load_settings(config_file).channels.hold_music.gain == 0.3


def test_an_alarm_passes_a_pause_by_default(config_file: Path) -> None:
    assert load_settings(config_file).channels.alarm.during_pause == "passes"


def test_the_programs_wait_during_a_pause_by_default(config_file: Path) -> None:
    assert load_settings(config_file).channels.programs.during_pause == "waits"


def test_the_hold_music_goes_on_unheard_during_a_pause_by_default(config_file: Path) -> None:
    assert load_settings(config_file).channels.hold_music.during_pause == "goes_on_unheard"


def test_only_the_hold_music_goes_on_unheard_during_a_pause_by_default(config_file: Path) -> None:
    channels = load_settings(config_file).channels
    named = {
        "voice": channels.voice,
        "alarm": channels.alarm,
        "notification": channels.notification,
        "clip": channels.clip,
        "programs": channels.programs,
        "hold_music": channels.hold_music,
    }
    unheard = {name for name, channel in named.items() if channel.during_pause == "goes_on_unheard"}
    assert unheard == {"hold_music"}


def test_a_channel_set_in_the_file_keeps_the_defaults_of_the_others(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[channels.voice]\ngain = 0.8\nduring_pause = "passes"\n', encoding="utf-8")
    assert (load_settings(path).channels.voice.gain, load_settings(path).channels.clip.gain) == (0.8, 1.0)


def test_the_voice_moves_by_steps_of_3_db_from_12_db_softer_to_6_db_louder_by_default(config_file: Path) -> None:
    voice = load_settings(config_file).channels.voice
    assert (voice.step, voice.ceiling, voice.floor) == (3.0, 6.0, -12.0)


def test_the_bounds_of_the_voice_set_in_the_file_keep_its_other_defaults(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[channels.voice]\nceiling = 3.0\n", encoding="utf-8")
    voice = load_settings(path).channels.voice
    assert (voice.gain, voice.step, voice.ceiling, voice.floor) == (1.0, 3.0, 3.0, -12.0)


@pytest.mark.parametrize(("key", "value"), [("step", 0.0), ("ceiling", -1.0), ("floor", 1.0)])
def test_a_bound_of_the_voice_on_the_wrong_side_stops_the_start(tmp_path: Path, key: str, value: float) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + f"[channels.voice]\n{key} = {value}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=key):
        _ = load_settings(path)


def test_a_channel_other_than_the_voice_takes_no_step(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[channels.clip]\nstep = 3.0\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="step"):
        _ = load_settings(path)


def test_the_bounds_of_the_voice_are_reloaded() -> None:
    assert {"step", "ceiling", "floor"} <= VoiceChannelSettings.reloadable


def test_a_negative_gain_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[channels.clip]\ngain = -1.0\nduring_pause = "waits"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="gain"):
        _ = load_settings(path)


def test_an_unknown_behaviour_during_a_pause_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[channels.clip]\ngain = 1.0\nduring_pause = "drops"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="during_pause"):
        _ = load_settings(path)


def test_the_former_clip_limits_say_that_a_clip_is_streamed(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[clips]\nlongest = 300.0\nlargest = 50000000\n", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"largest is gone: .*; clips\.longest is gone: a clip is streamed"):
        _ = load_settings(path)


def test_no_logging_section_is_set_by_default(config_file: Path) -> None:
    assert load_settings(config_file).logging is None


def test_the_logging_section_comes_from_the_config_file(config_file: Path) -> None:
    _ = config_file.write_text(f'{MINIMAL}\n[logging.loggers.httpx]\nlevel = "WARNING"\n', encoding="utf-8")
    assert load_settings(config_file).logging == {"loggers": {"httpx": {"level": "WARNING"}}}


def test_a_hang_is_reported_after_thirty_seconds_by_default(config_file: Path) -> None:
    assert load_settings(config_file).hang_after == 30.0


def test_a_hang_delay_must_be_positive(config_file: Path) -> None:
    _ = config_file.write_text(f"hang_after = 0\n{MINIMAL}", encoding="utf-8")
    with pytest.raises(SystemExit, match="hang_after"):
        _ = load_settings(config_file)


def test_the_bridge_waits_ten_seconds_for_the_yes_that_ends_a_session_by_default(config_file: Path) -> None:
    assert load_settings(config_file).confirm_end_within == 10.0


def test_the_wait_for_the_yes_that_ends_a_session_must_be_positive(config_file: Path) -> None:
    _ = config_file.write_text(f"confirm_end_within = 0\n{MINIMAL}", encoding="utf-8")
    with pytest.raises(SystemExit, match="confirm_end_within"):
        _ = load_settings(config_file)


def test_a_replaced_adapter_drains_for_thirty_seconds_by_default(config_file: Path) -> None:
    assert load_settings(config_file).drain_after == 30.0


def test_the_conformance_of_every_adapter_bounds_its_leaving_by_the_default_drain_delay(config_file: Path) -> None:
    assert load_settings(config_file).drain_after == DRAIN_AFTER


def test_a_drain_delay_must_be_positive(config_file: Path) -> None:
    _ = config_file.write_text(f"drain_after = 0\n{MINIMAL}", encoding="utf-8")
    with pytest.raises(SystemExit, match="drain_after"):
        _ = load_settings(config_file)


def language_files() -> list[str]:
    folder = files("aican.configuration") / "languages"
    return sorted(Path(entry.name).stem for entry in folder.iterdir() if entry.name.endswith(".toml"))


def test_every_language_shipped_can_be_chosen() -> None:
    assert language_files() == list(LANGUAGES)


def test_an_onnx_encoder_routes_the_acknowledgements_by_default(config_file: Path) -> None:
    assert load_settings(config_file).understanding.adapter == "onnx"


def test_the_routing_model_comes_from_its_adapters_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[understanding.onnx]\nmodel = "example/encoder-onnx"\n', encoding="utf-8")
    assert load_settings(path).understanding.tables() == {"onnx": {"model": "example/encoder-onnx"}}


def test_a_key_the_encoder_does_not_know_stops_the_start(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[understanding.onnx]\ncolour = "red"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match=r"onnx\.colour"):
        _ = load_settings(path)


def test_every_adapter_of_the_tool_calls_is_listed_by_default(config_file: Path) -> None:
    assert load_settings(config_file).tool_calls.adapters == ("dbus", "mcp", "argv")


def test_the_single_adapter_of_the_tool_calls_says_what_replaced_it() -> None:
    with pytest.raises(ValidationError, match=r"tool_calls\.adapter became tool_calls\.adapters"):
        _ = ToolCallsSettings.model_validate({"adapter": "dbus"})


def test_an_order_of_a_standard_is_declared_by_the_command_that_runs_it() -> None:
    tool = ToolSettings.model_validate({"alias": "VLC", "command": "vlc", "orders": {"Pause": "hush"}})
    assert tool.orders == {"Pause": OrderSettings(command="hush")}


def test_an_order_with_a_value_is_declared_with_its_scale() -> None:
    declared = {"Volume.Set": {"command": "loudness", "scale": 1.0}}
    tool = ToolSettings.model_validate({"alias": "VLC", "command": "vlc", "orders": declared})
    assert tool.orders == {"Volume.Set": OrderSettings(command="loudness", scale=1.0)}


def test_the_routing_threshold_stays_in_the_understanding_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[understanding]\nthreshold = 0.65\n", encoding="utf-8")
    assert load_settings(path).understanding.threshold == 0.65


def acknowledgement_of(tmp_path: Path, sections: str) -> AcknowledgementSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[acknowledgement]\n" + sections, encoding="utf-8")
    return load_settings(path).acknowledgement


def test_the_router_says_the_acknowledgements_and_is_the_fallback_by_default(config_file: Path) -> None:
    acknowledgement = load_settings(config_file).acknowledgement
    assert (acknowledgement.adapter, acknowledgement.fallback) == ("router", "router")


def test_the_settings_of_claude_codes_acknowledgements_come_from_its_table(tmp_path: Path) -> None:
    sections = 'adapter = "claude_code"\n[acknowledgement.claude_code]\nwait = 0.4\nmodel = "claude-haiku-5-5"\n'
    acknowledgement = acknowledgement_of(tmp_path, sections)
    assert acknowledgement.tables() == {"claude_code": {"wait": 0.4, "model": "claude-haiku-5-5"}}


def test_the_table_of_the_fallback_is_read_beside_the_adapters(tmp_path: Path) -> None:
    sections = 'adapter = "router"\nfallback = "claude_code"\n[acknowledgement.claude_code]\nmodel = "sonnet"\n'
    assert acknowledgement_of(tmp_path, sections).beside() == ("claude_code",)


def test_claude_codes_table_with_the_router_alone_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="not a section of the adapter chosen"):
        _ = acknowledgement_of(tmp_path, "[acknowledgement.claude_code]\nwait = 0.4\n")


def test_an_unknown_fallback_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="fallback: no adapter named ollama"):
        _ = acknowledgement_of(tmp_path, 'fallback = "ollama"\n')


def test_a_wrong_setting_of_the_fallback_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"claude_code\.turns"):
        _ = acknowledgement_of(tmp_path, 'fallback = "claude_code"\n[acknowledgement.claude_code]\nturns = 0\n')


@pytest.mark.parametrize("key", ["wait", "routed"])
def test_a_key_of_claude_code_left_in_the_shared_section_says_where_it_went(tmp_path: Path, key: str) -> None:
    with pytest.raises(SystemExit, match=rf"moved to acknowledgement\.claude_code\.{key}"):
        _ = acknowledgement_of(tmp_path, f'adapter = "claude_code"\n{key} = 1\n')


def test_the_removed_word_limit_of_the_acknowledgement_says_it_is_gone(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"acknowledgement\.most_words is gone: a written sentence"):
        _ = acknowledgement_of(tmp_path, 'adapter = "claude_code"\nmost_words = 6\n')


def test_an_unknown_acknowledgement_adapter_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="ollama"):
        _ = acknowledgement_of(tmp_path, 'adapter = "ollama"\n')


def tool_sound_of(tmp_path: Path, section: str) -> ToolSoundSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[tool_sound]\n" + section, encoding="utf-8")
    return load_settings(path).tool_sound


def test_pipewire_brings_the_tools_sound_back_by_default(config_file: Path) -> None:
    assert load_settings(config_file).tool_sound.adapter == "pipewire"


def test_the_tools_sound_is_held_for_a_fifth_of_a_second_by_default(config_file: Path) -> None:
    assert load_settings(config_file).tool_sound.held == 0.2


def test_an_existing_output_is_designated_in_the_adapters_section(tmp_path: Path) -> None:
    section = 'adapter = "pipewire"\n[tool_sound.pipewire.targets]\nprograms = "alsa_output.usb"\n'
    assert tool_sound_of(tmp_path, section).tables() == {"pipewire": {"targets": {"programs": "alsa_output.usb"}}}


def test_the_tools_sound_can_be_left_out(tmp_path: Path) -> None:
    assert tool_sound_of(tmp_path, 'adapter = "none"\n').adapter == "none"


def test_the_keys_every_tool_sound_shares_are_described_by_the_contract() -> None:
    properties = cast("dict[str, dict[str, str]]", TOOL_SOUND_SCHEMA["properties"])
    described = {name: field.description for name, field in ToolSoundSettings.model_fields.items()}
    assert described == {name: field["description"] for name, field in properties.items()}


def test_every_sound_below_the_voice_fades_to_nothing_in_five_seconds_by_default(config_file: Path) -> None:
    assert load_settings(config_file).ducking.fade == 5.0


def test_every_sound_below_the_voice_comes_back_after_half_a_second_of_quiet_by_default(config_file: Path) -> None:
    assert load_settings(config_file).ducking.quiet == 0.5


def test_the_ducking_is_set_in_its_own_section(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[ducking]\nlowered = 0.5\n", encoding="utf-8")
    assert load_settings(path).ducking.lowered == 0.5


def test_a_lowered_level_of_one_is_refused() -> None:
    with pytest.raises(ValidationError, match="lowered"):
        _ = DuckingSettings(lowered=1.0)


@pytest.mark.parametrize("key", ["lowered", "drop", "fade", "quiet", "rise"])
def test_a_former_ducking_key_of_the_tools_sound_says_what_replaced_it(tmp_path: Path, key: str) -> None:
    with pytest.raises(SystemExit, match=rf"tool_sound\.{key} moved to ducking\.{key}"):
        _ = tool_sound_of(tmp_path, f'adapter = "none"\n{key} = 0.5\n')


def test_a_lowered_level_above_full_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = DuckingSettings(lowered=1.5)


def test_a_drop_of_no_time_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = DuckingSettings(drop=0.0)


def test_an_empty_name_for_the_tool_sound_adapter_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = ToolSoundSettings(adapter="")


def with_tools(tmp_path: Path, extra: str) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + extra, encoding="utf-8")
    return path


VLC_AND_CHRONO = """
[[tools]]
alias = "VLC"
dbus = "org.mpris.MediaPlayer2.vlc"

[[tools]]
alias = "chrono"
command = "stopwatchctl"
mcp = { command = "stopwatchctl", args = ["mcp"] }
"""


def test_no_tool_is_declared_by_default(config_file: Path) -> None:
    assert load_settings(config_file).tools == ()


def test_each_tool_is_declared_with_its_alias_and_how_to_reach_it(tmp_path: Path) -> None:
    tools = load_settings(with_tools(tmp_path, VLC_AND_CHRONO)).tools
    assert [(tool.alias, tool.command, tool.read_by_sources()) for tool in tools] == [
        ("VLC", None, {"dbus": "org.mpris.MediaPlayer2.vlc"}),
        ("chrono", "stopwatchctl", {"mcp": {"command": "stopwatchctl", "args": ["mcp"]}}),
    ]


def test_a_tool_with_no_way_to_reach_it_is_refused() -> None:
    with pytest.raises(ValidationError, match="tool 'VLC' needs a command, or a key that says how it is reached"):
        _ = ToolSettings(alias="VLC")


@pytest.mark.parametrize("alias", ["", "../VLC", "VLC/stop", ".hidden", " VLC"])
def test_an_alias_that_is_not_a_spoken_name_is_refused(alias: str) -> None:
    with pytest.raises(ValidationError, match="alias"):
        _ = ToolSettings(alias=alias, command="vlc")


@pytest.mark.parametrize("alias", ["VLC", "timer", "chrono-2", "music player", "café"])
def test_a_spoken_name_is_an_alias(alias: str) -> None:
    assert ToolSettings(alias=alias, command="vlc").alias == alias


def test_an_alias_longer_than_64_characters_is_refused() -> None:
    with pytest.raises(ValidationError, match="alias"):
        _ = ToolSettings(alias="a" * 65, command="vlc")


def problems_of_settings(tmp_path: Path, settings: str) -> str:
    with pytest.raises(SystemExit) as refused:
        _ = load_settings(with_tools(tmp_path, settings))
    return str(refused.value)


def test_a_tool_its_source_refuses_stops_the_start_naming_the_tool_and_its_key(tmp_path: Path) -> None:
    wrong = '[[tools]]\nalias = "gh"\ncommand = "gh"\n[[tools]]\nalias = "VLC"\ndbus = "vlc"\n'
    assert "tools.1.dbus: " in problems_of_settings(tmp_path, wrong)


def test_a_tool_its_source_refuses_as_a_whole_stops_the_start_naming_the_tool(tmp_path: Path) -> None:
    wrong = '[[tools]]\nalias = "VLC"\ncommand = "vlc"\ndesktop = "vlc"\n'
    assert "tools.0: Value error, a desktop entry is named without a dbus name" in problems_of_settings(tmp_path, wrong)


def test_a_key_of_a_tool_no_source_reads_stops_the_start(tmp_path: Path) -> None:
    wrong = '[[tools]]\nalias = "VLC"\ncommand = "vlc"\nsoap = "vlc"\n'
    assert "tools.0.soap: no installed source of the command sheets reads this key" in problems_of_settings(
        tmp_path, wrong
    )


def test_a_tool_plays_on_the_programs_channel_by_default() -> None:
    assert ToolSettings(alias="VLC", command="vlc").channel == "programs"


@pytest.mark.parametrize("channel", ["programs", "alarm", "notification"])
def test_a_tool_may_be_declared_on_a_channel_an_outside_program_reaches(channel: str) -> None:
    assert ToolSettings.model_validate({"alias": "Clock", "command": "clock", "channel": channel}).channel == channel


@pytest.mark.parametrize("channel", ["voice", "clip", "hold_music", "music"])
def test_a_tool_cannot_be_declared_on_a_channel_of_the_bridge_or_one_that_does_not_exist(channel: str) -> None:
    with pytest.raises(ValidationError):
        _ = ToolSettings.model_validate({"alias": "Clock", "command": "clock", "channel": channel})


def test_the_channels_a_tool_may_be_declared_on_are_the_entries_of_the_tool_sound() -> None:
    channel = cast("dict[str, dict[str, object]]", ToolSettings.model_json_schema()["properties"])["channel"]
    assert channel["enum"] == [entry.value for entry in Entry]


def test_a_tool_sets_no_command_to_auto_by_default() -> None:
    assert ToolSettings(alias="VLC", command="vlc").auto == {}


def test_a_tool_declares_no_command_that_undoes_another_by_default() -> None:
    assert ToolSettings(alias="VLC", command="vlc").undo == {}


def test_a_tool_reads_the_command_that_undoes_another() -> None:
    undo = {"org.example.Light.On": "org.example.Light.Off"}
    assert ToolSettings.model_validate({"alias": "Lamp", "command": "lamp", "undo": undo}).undo == undo


def test_a_tool_reads_whether_each_command_is_auto() -> None:
    auto = {"org.mpris.MediaPlayer2.Quit": True, "org.mpris.MediaPlayer2.Player.Stop": False}
    assert ToolSettings(alias="VLC", command="vlc", auto=auto).auto == auto


def test_two_tools_with_the_same_alias_whatever_its_case_are_refused(tmp_path: Path) -> None:
    twice = '[[tools]]\nalias = "VLC"\ncommand = "vlc"\n[[tools]]\nalias = "vlc"\ncommand = "cvlc"\n'
    with pytest.raises(SystemExit, match="two tools share an alias"):
        _ = load_settings(with_tools(tmp_path, twice))


def test_command_sheets_are_kept_in_the_user_data_directory_by_default() -> None:
    assert CommandSheetsSettings().directory == user_data_path("aican") / "sheets"


def test_the_sources_of_a_sheet_are_tried_in_their_default_order() -> None:
    assert CommandSheetsSettings().sources == ("mcp", "openapi", "dbus", "cobra", "argcomplete")


def test_a_source_listed_twice_is_refused() -> None:
    with pytest.raises(ValidationError, match="an adapter is listed twice"):
        _ = CommandSheetsSettings(sources=("cobra", "cobra"))


def test_an_unknown_source_stops_the_start(tmp_path: Path) -> None:
    wrong = '[command_sheets]\nsources = ["help"]\n'
    assert "no adapter named help is installed" in problems_of_settings(tmp_path, wrong)


def test_a_source_checks_its_own_table(tmp_path: Path) -> None:
    assert "cobra.depth: " in problems_of_settings(tmp_path, "[command_sheets.cobra]\ndepth = 4\n")


def test_the_keys_the_sources_read_are_in_the_schema_of_a_tool(schema: dict[str, JsonValue]) -> None:
    tool = cast("dict[str, dict[str, dict[str, object]]]", schema["$defs"])["ToolSettings"]
    assert {"alias", "command", "mcp", "dbus", "launch"} <= tool["properties"].keys()


def test_a_key_no_source_reads_is_refused_by_the_schema_of_a_tool(schema: dict[str, JsonValue]) -> None:
    assert cast("dict[str, dict[str, object]]", schema["$defs"])["ToolSettings"]["additionalProperties"] is False


def test_the_example_declares_tools_that_load() -> None:
    assert load_settings(EXAMPLE).tools


def test_the_directory_of_the_sheets_may_start_from_the_home() -> None:
    assert CommandSheetsSettings.model_validate({"directory": "~/sheets"}).directory == Path.home() / "sheets"


def _properties(schema: dict[str, JsonValue]) -> list[tuple[str, dict[str, JsonValue]]]:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema.get("$defs", {}))
    objects = [("Settings", schema), *definitions.items()]
    return [
        (f"{name}.{key}", cast("dict[str, JsonValue]", value))
        for name, definition in objects
        for key, value in cast("dict[str, JsonValue]", definition.get("properties", {})).items()
    ]


def test_every_setting_is_described_in_the_schema_its_documentation_is_generated_from(
    schema: dict[str, JsonValue],
) -> None:
    undescribed = [name for name, value in _properties(schema) if "description" not in value]
    assert undescribed == []


def _machine_paths_in(text: str) -> list[str]:
    return [str(path) for path in (Path.home(), user_runtime_path()) if str(path) in text]


def test_the_schema_gives_no_default_path_of_the_machine_it_is_generated_on(schema: dict[str, JsonValue]) -> None:
    assert _machine_paths_in(json.dumps(schema)) == []


def _titles(value: JsonValue) -> list[str]:
    match value:
        case dict():
            own = [str(value["title"])] if "title" in value else []
            return own + [title for item in value.values() for title in _titles(item)]
        case list():
            return [title for item in value for title in _titles(item)]
        case _:
            return []


def test_the_schema_titles_only_the_settings_so_that_each_description_shows(schema: dict[str, JsonValue]) -> None:
    assert _titles(schema) == ["aican settings"]


def recording_of(tmp_path: Path, section: str) -> RecordingSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[recording]\n" + section, encoding="utf-8")
    return load_settings(path).recording


def test_nothing_is_recorded_by_default(config_file: Path) -> None:
    assert load_settings(config_file).recording.adapter == "none"


def test_the_agent_has_no_output_by_default(config_file: Path) -> None:
    assert load_settings(config_file).agent_output.adapters == ()


def test_no_history_is_kept_by_default(config_file: Path) -> None:
    assert not load_settings(config_file).agent_output.history


def test_the_history_keeps_seven_days_by_default(config_file: Path) -> None:
    assert load_settings(config_file).agent_output.retention == 7


def test_the_history_keeps_at_least_a_day(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[agent_output]\nretention = 0\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="retention"):
        _ = load_settings(path)


def test_an_output_of_the_agent_lacking_a_setting_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + '[agent_output]\nadapters = ["file"]\n', encoding="utf-8")
    with pytest.raises(SystemExit, match=r"file\.path"):
        _ = load_settings(path)


def test_the_recordings_keep_seven_days_by_default() -> None:
    assert RecordingSettings().retention == 7


def test_the_recording_in_files_is_turned_on_by_its_adapter(tmp_path: Path) -> None:
    assert recording_of(tmp_path, 'adapter = "files"\n').adapter == "files"


def test_the_table_of_the_files_is_handed_as_it_is(tmp_path: Path) -> None:
    section = 'adapter = "files"\n[recording.files]\nplayed = false\n'
    assert recording_of(tmp_path, section).tables() == {"files": {"played": False}}


def test_keeping_the_recordings_forever_is_asked_in_words(tmp_path: Path) -> None:
    assert recording_of(tmp_path, 'adapter = "files"\nretention = "forever"\n').retention == "forever"


def test_the_files_settings_without_their_adapter_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="files"):
        _ = recording_of(tmp_path, "[recording.files]\nheard = false\n")


def test_the_recording_is_turned_on_from_the_environment(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_RECORDING__ADAPTER", "files")
    assert load_settings(config_file).recording.adapter == "files"


def test_a_take_ends_after_a_second_and_a_half_of_silence_by_default() -> None:
    assert RecordingSettings().silence == 1.5


def test_a_take_lasts_five_minutes_at_most_by_default() -> None:
    assert RecordingSettings().longest == 300.0


def test_the_recording_checks_for_the_end_of_a_take_twice_a_second_by_default() -> None:
    assert RecordingSettings().patience == 0.5


def test_a_sound_late_by_sixty_milliseconds_or_less_follows_the_previous_one_by_default() -> None:
    assert RecordingSettings().jitter == 0.06


def test_how_takes_are_cut_and_laid_comes_from_the_recording_section(tmp_path: Path) -> None:
    section = 'adapter = "files"\nsilence = 2.0\nlongest = 60.0\npatience = 0.25\njitter = 0.0\n'
    recording = recording_of(tmp_path, section)
    assert (recording.silence, recording.longest, recording.patience, recording.jitter) == (2.0, 60.0, 0.25, 0.0)


def test_a_silence_of_no_time_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="silence"):
        _ = RecordingSettings(silence=0.0)


def test_a_negative_jitter_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="jitter"):
        _ = RecordingSettings(jitter=-0.01)


def test_local_control_listens_on_the_session_bus_by_default(config_file: Path) -> None:
    assert load_settings(config_file).local_control.adapter == "dbus"


def test_a_timer_and_a_task_are_the_kinds_of_notification_by_default(config_file: Path) -> None:
    assert load_settings(config_file).local_control.notifications == {"timer": 60.0, "task": 600.0}


def test_local_control_may_be_left_out() -> None:
    assert LocalControlSettings.model_validate({"adapter": "none"}).adapter == "none"


def test_a_kind_of_notification_may_be_added_with_its_delay() -> None:
    assert LocalControlSettings.model_validate({"notifications": {"mail": 30}}).notifications == {"mail": 30.0}


def test_a_kind_of_notification_that_never_waits_is_refused() -> None:
    with pytest.raises(ValidationError, match="notifications"):
        _ = LocalControlSettings.model_validate({"notifications": {"timer": 0}})


def test_local_control_with_no_kind_of_notification_is_refused() -> None:
    with pytest.raises(ValidationError, match="notifications"):
        _ = LocalControlSettings.model_validate({"notifications": {}})


def test_every_notification_can_be_cut_by_default(config_file: Path) -> None:
    control = load_settings(config_file).local_control
    assert (control.uninterruptible, control.uninterruptible_for) == (frozenset(), 3.0)


def test_a_kind_of_notification_may_be_uninterruptible() -> None:
    control = LocalControlSettings.model_validate({"uninterruptible": ["timer"], "uninterruptible_for": 2.0})
    assert (control.uninterruptible, control.uninterruptible_for) == (frozenset({"timer"}), 2.0)


def test_an_uninterruptible_kind_that_is_no_kind_of_notification_is_refused() -> None:
    with pytest.raises(ValidationError, match="uninterruptible names alarm, siren, which notifications does not"):
        _ = LocalControlSettings.model_validate({"uninterruptible": ["siren", "alarm", "timer"]})


def test_a_notification_uninterruptible_for_no_time_is_refused() -> None:
    with pytest.raises(ValidationError, match="uninterruptible_for"):
        _ = LocalControlSettings.model_validate({"uninterruptible_for": 0})


def input_processing_of(tmp_path: Path, section: str) -> InputProcessingSettings:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + "[input_processing]\n" + section, encoding="utf-8")
    return load_settings(path).input_processing


def test_what_is_heard_is_not_processed_by_default(config_file: Path) -> None:
    assert load_settings(config_file).input_processing == InputProcessingSettings()


def test_a_sound_late_by_sixty_milliseconds_or_less_follows_the_previous_one_in_the_reference_by_default() -> None:
    assert InputProcessingSettings().jitter == 0.06


def test_the_echo_is_cancelled_by_livekit_when_its_adapter_is_chosen(tmp_path: Path) -> None:
    assert input_processing_of(tmp_path, 'adapter = "livekit"\n').adapter == "livekit"


def test_the_alignment_of_the_reference_and_the_table_of_the_adapter_come_from_the_section(tmp_path: Path) -> None:
    section = 'adapter = "livekit"\njitter = 0.0\n[input_processing.livekit]\nstream_delay = 0.23\n'
    chosen = input_processing_of(tmp_path, section)
    assert (chosen.jitter, chosen.tables()) == (0.0, {"livekit": {"stream_delay": 0.23}})


def test_a_negative_jitter_of_the_reference_stops_the_start() -> None:
    with pytest.raises(ValidationError):
        _ = InputProcessingSettings(jitter=-0.01)


def test_a_stream_delay_webrtc_does_not_accept_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"livekit\.stream_delay"):
        _ = input_processing_of(tmp_path, 'adapter = "livekit"\n[input_processing.livekit]\nstream_delay = 0.501\n')


def test_the_livekit_settings_without_their_adapter_stop_the_start(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="livekit"):
        _ = input_processing_of(tmp_path, "[input_processing.livekit]\nstream_delay = 0.1\n")


def test_the_estimator_named_where_it_was_says_where_it_went(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="delay_estimator"):
        _ = input_processing_of(tmp_path, '[input_processing.follow]\nadapter = "none"\n')


def test_the_input_processing_is_chosen_from_the_environment(
    config_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AICAN_INPUT_PROCESSING__ADAPTER", "livekit")
    assert load_settings(config_file).input_processing.adapter == "livekit"


def test_channels_that_are_not_a_table_stop_the_start() -> None:
    with pytest.raises(ValidationError, match="channels"):
        _ = Settings.model_validate({"transport": {"adapter": "mumble"}, "channels": 3})


@pytest.mark.parametrize("ceiling", [-2.5, -0.5])
def test_a_ceiling_of_the_master_out_of_its_bounds_is_refused(tmp_path: Path, ceiling: float) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(MINIMAL + f"[master]\nceiling = {ceiling}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="master"):
        _ = load_settings(path)
