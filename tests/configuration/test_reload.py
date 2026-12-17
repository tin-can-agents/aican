import sys
import tomllib
from pathlib import Path
from typing import Final

import anyio
import pytest

from aican.configuration.reload import (
    Loaded,
    NotAllowed,
    Overridden,
    Reloaded,
    Unreadable,
    hold_music_changed,
    kept,
    kept_logging,
    kept_voice,
    logging_changed,
    read_settings,
    reloaded,
    tuned,
    voice_changed,
    with_transport,
)
from aican.configuration.settings import EndOfTurnRuleSettings, Settings

AGENT: Final = '[assistant.acp]\ncommand = "agent"\n'
MUMBLE: Final = """
[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""

SMART_TURN: Final = """
[end_of_turn]
adapter = "smart_turn"
"""

NO_TOOL_SOUND: Final = """
[tool_sound]
adapter = "none"
"""

ANOTHER_VOICE: Final = """
[speech_synthesis]
[speech_synthesis.openai]
model = "other"
voice = "fr_female"
first_audio_timeout = 9.0
health = "/healthz"
[[channels.voice.effects.ffmpeg.chain]]
effect = "speed"
factor = 1.2
"""

ANOTHER_HOLD_MUSIC: Final = """
[hold_music]
fade_in = 2.0
fade_out = 2.0
[hold_music.file]
path = "/music.mp3"
"""

NO_ENVIRONMENT: dict[str, str] = {}

LATE_TOOL_SOUND: Final = """
[tool_sound]
adapter = "late"
"""

INSTALLED_WHILE_RUNNING: Final = """
import sys
from pathlib import Path

from aican.configuration.reload import read_settings

site = Path(sys.argv[1])
config = Path(sys.argv[2])
before = type(read_settings(config)).__name__
distribution = site / "late-0.dist-info"
distribution.mkdir(parents=True)
_ = (distribution / "METADATA").write_text("Metadata-Version: 2.1\\nName: late\\nVersion: 0\\n", encoding="utf-8")
entries = "[aican.tool_sounds]\\nlate = aican_tool_sound_none.adapter:NoToolSoundAdapter\\n"
_ = (distribution / "entry_points.txt").write_text(entries, encoding="utf-8")
_ = sys.stdout.write(f"{before} {type(read_settings(config)).__name__}")
"""


def file_of(*sections: str) -> dict[str, object]:
    return tomllib.loads("\n".join((*sections, MUMBLE)))


def reload_of(before: dict[str, object], after: dict[str, object], environ: dict[str, str]) -> Reloaded:
    return reloaded(
        running=Loaded(settings=Settings.model_validate(before), file=before),
        loaded=Loaded(settings=Settings.model_validate(after), file=after),
        environ=environ,
    )


def changed(before: str, after: str) -> Reloaded:
    return reload_of(file_of(before), file_of(after), NO_ENVIRONMENT)


def test_a_changed_settle_is_applied() -> None:
    assert changed("", "[end_of_turn]\nsettle = 2.0").settings.end_of_turn.settle == 2.0


TURN_RULES = """
[end_of_turn]
combine = "all_agree"

[[end_of_turn.rules]]
silence = 2.0
turn_probability = 0.9
complete_text = true
"""


def test_changed_rules_of_the_end_of_turn_are_applied() -> None:
    assert changed("", TURN_RULES).settings.end_of_turn.rules == (
        EndOfTurnRuleSettings(silence=2.0, turn_probability=0.9, complete_text=True),
    )


def test_the_rules_of_the_end_of_turn_are_named_as_applied() -> None:
    assert changed("", TURN_RULES).applied == ("end_of_turn.combine", "end_of_turn.rules")


def test_the_settings_applied_are_named() -> None:
    assert changed("", "[end_of_turn]\nsettle = 2.0").applied == ("end_of_turn.settle",)


def test_a_changed_whisper_model_is_applied() -> None:
    reload = changed("", '[speech_recognition.faster_whisper]\nmodel = "small"')
    assert reload.settings.speech_recognition.tables() == {"faster_whisper": {"model": "small"}}


def test_a_changed_whisper_model_is_named_as_applied() -> None:
    reload = changed("", '[speech_recognition.faster_whisper]\nmodel = "small"')
    assert reload.applied == ("speech_recognition.faster_whisper.model",)


def test_a_changed_whisper_model_needs_no_restart() -> None:
    reload = changed("", '[speech_recognition.faster_whisper]\nmodel = "small"')
    assert reload.restart == ()


def test_a_setting_applied_needs_no_restart() -> None:
    assert changed("", "[end_of_turn]\nsettle = 2.0").restart == ()


def test_an_unchanged_file_applies_nothing() -> None:
    assert changed("", "").applied == ()


def test_the_reloaded_file_becomes_the_running_one() -> None:
    after = file_of("[end_of_turn]\nsettle = 2.0")
    assert reload_of(file_of(), after, NO_ENVIRONMENT).file == after


def test_the_voice_activity_thresholds_and_durations_are_applied() -> None:
    reload = changed(
        "",
        """
        [voice_activity]
        volume_threshold = 400.0
        longest = 20.0
        shortest_voice = 0.2
        preroll = 0.4
        barge_in = 0.6
        barge_window = 1.5
        voice_lag = 0.1
        [voice_activity.silero]
        voice_probability = 0.6
        """,
    )
    assert reload.applied == (
        "voice_activity.barge_in",
        "voice_activity.barge_window",
        "voice_activity.longest",
        "voice_activity.preroll",
        "voice_activity.shortest_voice",
        "voice_activity.silero.voice_probability",
        "voice_activity.voice_lag",
        "voice_activity.volume_threshold",
    )


def test_the_silence_that_ends_a_sentence_is_applied() -> None:
    assert changed("", "[end_of_turn]\nsilence = 1.0").settings.end_of_turn.silence == 1.0


def test_the_timings_and_threshold_of_smart_turn_are_applied() -> None:
    reload = changed(
        SMART_TURN,
        SMART_TURN + "[end_of_turn.smart_turn]\nshort_pause = 0.3\nunfinished_silence = 2.5\nturn_threshold = 0.7",
    )
    assert reload.applied == (
        "end_of_turn.smart_turn.short_pause",
        "end_of_turn.smart_turn.turn_threshold",
        "end_of_turn.smart_turn.unfinished_silence",
    )


def test_the_settle_is_applied_when_the_end_of_turn_changes_adapter() -> None:
    assert "end_of_turn.settle" in changed("", SMART_TURN + "settle = 2.0").applied


def test_a_new_end_of_turn_adapter_is_applied() -> None:
    assert "end_of_turn.adapter" in changed("", SMART_TURN).applied


def test_a_new_end_of_turn_adapter_needs_no_restart() -> None:
    assert changed("", SMART_TURN).restart == ()


def test_the_silence_every_end_of_turn_shares_is_applied_when_the_adapter_changes() -> None:
    assert "end_of_turn.silence" in changed("", SMART_TURN + "silence = 1.0").applied


def test_the_table_of_an_adapter_left_behind_goes_with_it() -> None:
    reload = changed(
        SMART_TURN + "[end_of_turn.smart_turn]\nturn_threshold = 0.7", '[end_of_turn]\nadapter = "silence"'
    )
    assert reload.settings.end_of_turn.tables() == {}


def test_a_new_voice_detector_table_is_applied() -> None:
    reload = changed("", "[voice_activity.silero]\nvoice_probability = 0.6")
    assert reload.applied == ("voice_activity.silero.voice_probability",)


def test_a_new_acknowledgement_adapter_is_applied_with_its_settings() -> None:
    reload = changed("", '[acknowledgement]\nadapter = "claude_code"\n[acknowledgement.claude_code]\nmodel = "sonnet"')
    assert {"acknowledgement.adapter", "acknowledgement.claude_code.model"} <= set(reload.applied)
    assert reload.restart == ()


def test_the_acknowledgement_goes_back_to_the_router() -> None:
    assert changed('[acknowledgement]\nadapter = "claude_code"', "").settings.acknowledgement.adapter == "router"


def test_the_ducking_is_applied() -> None:
    reload = changed("", "[ducking]\nlowered = 0.2\ndrop = 0.2\nfade = 8.0\nquiet = 1.0\nrise = 1.0")
    assert reload.applied == ("ducking.drop", "ducking.fade", "ducking.lowered", "ducking.quiet", "ducking.rise")


def test_the_sound_held_of_the_tools_is_applied() -> None:
    assert changed("", "[tool_sound]\nheld = 0.3").applied == ("tool_sound.held",)


def test_the_sound_held_of_the_tools_is_applied_when_it_changes_adapter() -> None:
    assert changed("", NO_TOOL_SOUND + "held = 0.3").applied == ("tool_sound.held",)


LIVEKIT: Final = """
[input_processing]
adapter = "livekit"
"""


def test_the_alignment_of_the_reference_and_the_delay_livekit_is_told_are_applied() -> None:
    reload = changed(LIVEKIT, LIVEKIT + "jitter = 0.0\n[input_processing.livekit]\nstream_delay = 0.23")
    assert reload.applied == ("input_processing.jitter", "input_processing.livekit.stream_delay")


def transport_with(line: str) -> dict[str, object]:
    return tomllib.loads(f"{AGENT}{MUMBLE}{line}")


def test_the_delay_of_the_reference_in_the_table_of_the_transport_is_applied() -> None:
    reload = reload_of(transport_with(""), transport_with("reference_delay = 0.45"), NO_ENVIRONMENT)
    assert reload.applied == ("transport.mumble.reference_delay",)


def test_the_delay_of_the_reference_in_the_table_of_the_transport_needs_no_restart() -> None:
    reload = reload_of(transport_with(""), transport_with("reference_delay = 0.45"), NO_ENVIRONMENT)
    assert reload.restart == ()


def test_the_rest_of_the_table_of_the_transport_waits_for_the_next_start() -> None:
    reload = reload_of(transport_with(""), transport_with("reference_delay = 0.45\nport = 64739"), NO_ENVIRONMENT)
    assert reload.restart == ("transport.mumble.port",)


def test_the_people_listened_to_wait_for_the_next_start() -> None:
    reload = reload_of(transport_with(""), transport_with('listened = ["a1b2"]'), NO_ENVIRONMENT)
    assert reload.restart == ("transport.mumble.listened",)


def test_how_the_delay_of_the_echo_is_followed_is_applied() -> None:
    reload = changed(LIVEKIT, LIVEKIT + "[input_processing.follow]\nevery = 0.5\nstrength = 0.2")
    assert reload.applied == ("input_processing.follow.every", "input_processing.follow.strength")


def test_how_the_delay_of_the_echo_is_followed_is_applied_when_the_input_processing_changes_adapter() -> None:
    reload = changed("", LIVEKIT + "[input_processing.follow]\nwindow = 1.5")
    assert reload.applied == ("input_processing.adapter", "input_processing.follow.window")


def test_a_new_acknowledgement_adapter_is_applied() -> None:
    assert "acknowledgement.adapter" in changed("", '[acknowledgement]\nadapter = "claude_code"').applied


def test_a_new_input_processing_adapter_is_applied() -> None:
    assert changed("", LIVEKIT).applied == ("input_processing.adapter",)


def test_the_delay_of_the_hold_music_is_applied() -> None:
    assert changed("", "[hold_music]\ndelay = 3.0").applied == ("hold_music.delay",)


def test_the_wait_for_an_assistant_never_heard_from_is_applied() -> None:
    reload = changed("", "[assistant.acp]\nunanswered_after = 20.0")
    assert reload.applied == ("assistant.acp.unanswered_after",)


def test_a_new_command_of_the_agent_needs_a_restart_while_the_wait_is_applied() -> None:
    reload = changed("", '[assistant.acp]\nunanswered_after = 20.0\ncommand = "another-agent"')
    assert (reload.applied, reload.restart) == (
        ("assistant.acp.unanswered_after",),
        ("assistant.acp.command",),
    )


def test_a_wait_removed_from_the_file_goes_back_to_its_default() -> None:
    reload = changed("[assistant.acp]\nunanswered_after = 20.0", "")
    assert reload.settings.assistant.tables() == {"acp": {}}


def test_the_threshold_of_the_understanding_is_applied() -> None:
    assert changed("", "[understanding]\nthreshold = 0.65").applied == ("understanding.threshold",)


def test_the_effects_of_the_voice_are_applied() -> None:
    reload = changed("", '[[channels.voice.effects.ffmpeg.chain]]\neffect = "compressor"')
    assert reload.applied == ("channels.voice.effects.ffmpeg.chain",)


def test_the_cache_directory_is_applied() -> None:
    reload = changed("", '[speech_synthesis]\ncache_directory = "/tmp/cache"')
    assert reload.applied == ("speech_synthesis.cache_directory",)


def test_the_voice_is_applied() -> None:
    reload = changed("", ANOTHER_VOICE)
    assert reload.applied == (
        "channels.voice.effects.ffmpeg.chain",
        "speech_synthesis.openai.first_audio_timeout",
        "speech_synthesis.openai.health",
        "speech_synthesis.openai.model",
        "speech_synthesis.openai.voice",
    )


def test_the_table_of_the_speech_adapter_is_applied_whole() -> None:
    reload = changed(
        "[speech_synthesis.openai]\ntimeout = 30.0",
        "[speech_synthesis.openai]\ntimeout = 60.0\nfirst_audio_timeout = 50.0",
    )
    assert (reload.applied, reload.restart) == (
        ("speech_synthesis.openai.first_audio_timeout", "speech_synthesis.openai.timeout"),
        (),
    )


def test_the_address_of_the_speech_server_is_applied() -> None:
    reload = changed("", '[speech_synthesis.openai]\nurl = "http://other:8000"\ntimeout = 60.0\nconnect_timeout = 9.0')
    assert reload.applied == (
        "speech_synthesis.openai.connect_timeout",
        "speech_synthesis.openai.timeout",
        "speech_synthesis.openai.url",
    )


def test_a_table_the_new_file_drops_goes_back_to_its_defaults() -> None:
    reload = changed("[speech_synthesis.openai]\ntimeout = 30.0", "")
    assert reload.applied == ("speech_synthesis.openai.timeout",)


def test_another_speech_adapter_keeps_the_running_tables_and_needs_a_restart() -> None:
    running = settings_of("[speech_synthesis.openai]\ntimeout = 30.0")
    loaded = settings_of('[speech_synthesis]\nadapter = "other"\n[speech_synthesis.other]\nspeed = 3')
    assert tuned(running, loaded).speech_synthesis == running.speech_synthesis


def test_the_hold_music_is_applied() -> None:
    reload = changed("", ANOTHER_HOLD_MUSIC)
    assert reload.applied == (
        "hold_music.fade_in",
        "hold_music.fade_out",
        "hold_music.file.path",
    )


def test_another_hold_music_adapter_is_applied_with_its_table() -> None:
    reload = changed("", '[hold_music]\nadapter = "folder"\n[hold_music.folder]\ndirectories = ["/music"]')
    assert reload.applied == ("hold_music.adapter", "hold_music.folder.directories")


def test_the_table_of_an_adapter_no_longer_chosen_is_dropped_with_it() -> None:
    before = '[hold_music]\nadapter = "folder"\n[hold_music.folder]\ndirectories = ["/music"]'
    assert changed(before, '[hold_music]\nadapter = "none"').restart == ()


def test_the_startup_music_needs_a_restart() -> None:
    reload = changed("", '[hold_music.startup]\nadapter = "file"\n[hold_music.startup.file]\npath = "/s.ogg"')
    assert reload.restart == ("hold_music.startup.adapter", "hold_music.startup.file.path")


def test_the_startup_music_stays_what_it_was_when_the_hold_music_is_applied() -> None:
    reload = changed("", '[hold_music]\nfade_in = 0.5\n[hold_music.startup]\nadapter = "file"')
    assert reload.settings.hold_music.startup.adapter == "none"


def test_the_ceiling_of_the_master_is_applied() -> None:
    assert changed("", "[master]\nceiling = -1.0").applied == ("master.ceiling",)


def test_the_effects_of_any_channel_are_applied() -> None:
    reload = changed("", '[[channels.hold_music.effects.ffmpeg.chain]]\neffect = "compressor"')
    assert reload.applied == ("channels.hold_music.effects.ffmpeg.chain",)


def test_the_channels_are_applied() -> None:
    reload = changed("", '[channels.clip]\ngain = 0.5\n[channels.alarm]\nduring_pause = "waits"')
    assert reload.applied == ("channels.alarm.during_pause", "channels.clip.gain")


def test_the_folders_of_the_clips_need_a_restart() -> None:
    assert changed("", '[clips.source.folder]\ndirectories = ["/tmp"]').restart == ("clips.source.folder.directories",)


def test_the_logging_is_applied() -> None:
    reload = changed("", 'log_retention = 3\n[logging.root]\nlevel = "DEBUG"')
    assert reload.applied == ("log_retention", "logging", "logging.root.level")


def test_the_log_file_needs_a_restart() -> None:
    assert changed("", 'log_file = "/tmp/other.log"').restart == ("log_file",)


def test_the_telemetry_files_are_applied() -> None:
    reload = changed("", '[telemetry.opentelemetry]\ndirectory = "/tmp/telemetry"\nretention = 3')
    assert reload.applied == ("telemetry.opentelemetry.directory", "telemetry.opentelemetry.retention")


def test_the_wait_before_a_hang_is_reported_is_applied() -> None:
    assert changed("", "hang_after = 45.0").applied == ("hang_after",)


def test_the_delay_a_replaced_adapter_drains_needs_a_restart() -> None:
    assert changed("", "drain_after = 10.0").restart == ("drain_after",)


def test_the_wait_for_the_yes_that_ends_a_session_needs_a_restart() -> None:
    assert changed("", "confirm_end_within = 20.0").restart == ("confirm_end_within",)


def test_the_language_needs_a_restart() -> None:
    assert changed("", 'language = "fr"').restart == ("language",)


def moved_server() -> dict[str, object]:
    return tomllib.loads(MUMBLE.replace("voice.example.org", "other.example.org"))


def overridden_by(environ: dict[str, str]) -> tuple[Overridden, ...]:
    return reload_of(file_of(), moved_server(), environ).overridden


def test_a_key_changed_in_the_file_but_set_by_the_environment_is_named_with_its_variable() -> None:
    assert overridden_by({"AICAN_TRANSPORT__MUMBLE__HOST": "env.example.org"}) == (
        Overridden(key="transport.mumble.host", variable="AICAN_TRANSPORT__MUMBLE__HOST"),
    )


def test_a_variable_that_sets_a_whole_section_overrides_its_keys() -> None:
    assert overridden_by({"AICAN_TRANSPORT": "{}"}) == (
        Overridden(key="transport.mumble.host", variable="AICAN_TRANSPORT"),
    )


def test_a_variable_is_recognised_whatever_its_case() -> None:
    assert overridden_by({"aican_transport__mumble__host": "env.example.org"}) == (
        Overridden(key="transport.mumble.host", variable="aican_transport__mumble__host"),
    )


def test_a_variable_of_another_key_overrides_nothing() -> None:
    assert overridden_by({"AICAN_TRANSPORT__MUMBLE__PORT": "1"}) == ()


def test_a_variable_with_a_longer_name_overrides_nothing() -> None:
    assert overridden_by({"AICAN_TRANSPORT__MUMBLE__HOSTNAME": "env.example.org"}) == ()


def test_a_variable_of_another_program_overrides_nothing() -> None:
    assert overridden_by({"TRANSPORT__MUMBLE__HOST": "env.example.org"}) == ()


def test_a_key_set_by_the_environment_and_unchanged_in_the_file_is_not_named() -> None:
    environ = {"AICAN_TRANSPORT__MUMBLE__HOST": "env.example.org"}
    assert reload_of(file_of(), file_of(), environ).overridden == ()


def written(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    _ = path.write_text(text, encoding="utf-8")
    return path


def reason_of(read: Loaded | Unreadable) -> str:
    assert isinstance(read, Unreadable)
    return read.reason


def loaded_from(read: Loaded | Unreadable) -> Loaded:
    assert isinstance(read, Loaded)
    return read


def test_a_valid_file_gives_its_settings(tmp_path: Path) -> None:
    read = read_settings(written(tmp_path, AGENT + MUMBLE + "[end_of_turn]\nsettle = 2.0"))
    assert loaded_from(read).settings.end_of_turn.settle == 2.0


def test_a_valid_file_gives_its_content(tmp_path: Path) -> None:
    assert loaded_from(read_settings(written(tmp_path, AGENT + MUMBLE))).file == tomllib.loads(AGENT + MUMBLE)


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    assert "No such file" in reason_of(read_settings(tmp_path / "config.toml"))


def test_a_file_that_is_not_toml_is_refused(tmp_path: Path) -> None:
    assert "not valid TOML" in reason_of(read_settings(written(tmp_path, MUMBLE + "[end_of_turn\n")))


def test_an_invalid_value_is_refused_with_its_key(tmp_path: Path) -> None:
    text = MUMBLE + "[voice_activity]\nshortest_voice = 0.9\nbarge_in = 0.5"
    assert "voice_activity" in reason_of(read_settings(written(tmp_path, text)))


def test_an_invalid_value_is_refused_without_the_value(tmp_path: Path) -> None:
    text = MUMBLE.replace('password = "secret"', 'password = ["hunter2"]')
    assert "hunter2" not in reason_of(read_settings(written(tmp_path, text)))


def test_an_invalid_value_is_refused_with_the_path_to_it(tmp_path: Path) -> None:
    text = MUMBLE.replace('password = "secret"', 'password = ["hunter2"]')
    assert "mumble.password: Input should be a valid string" in reason_of(read_settings(written(tmp_path, text)))


async def read_before_and_after_an_install(tmp_path: Path) -> str:
    site = tmp_path / "site"
    config = written(tmp_path, AGENT + MUMBLE + LATE_TOOL_SOUND)
    ran = await anyio.run_process(
        [sys.executable, "-B", "-c", INSTALLED_WHILE_RUNNING, str(site), str(config)],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PYTHONPATH": str(site)},
    )
    return ran.stdout.decode()


@pytest.mark.anyio
async def test_an_adapter_installed_while_the_bridge_runs_is_found_when_the_settings_are_reloaded(
    tmp_path: Path,
) -> None:
    assert await read_before_and_after_an_install(tmp_path) == "Unreadable Loaded"


def settings_of(*sections: str) -> Settings:
    return Settings.model_validate(file_of(*sections))


def test_another_voice_changes_the_voice() -> None:
    assert voice_changed(settings_of(), settings_of(ANOTHER_VOICE))


def test_another_cache_directory_changes_the_voice() -> None:
    assert voice_changed(settings_of(), settings_of('[speech_synthesis]\ncache_directory = "/tmp/cache"'))


def test_another_effect_changes_the_voice() -> None:
    effect = '[[channels.voice.effects.ffmpeg.chain]]\neffect = "compressor"'
    assert voice_changed(settings_of(), settings_of(effect))


def test_another_gain_of_the_channel_of_the_voice_leaves_the_voice() -> None:
    assert not voice_changed(settings_of(), settings_of("[channels.voice]\ngain = 0.5"))


def test_a_free_setting_leaves_the_voice() -> None:
    assert not voice_changed(settings_of(), settings_of("[end_of_turn]\nsettle = 2.0"))


def test_another_hold_music_changes_the_hold_music() -> None:
    assert hold_music_changed(settings_of(), settings_of(ANOTHER_HOLD_MUSIC))


def test_the_delay_of_the_hold_music_leaves_the_hold_music() -> None:
    assert not hold_music_changed(settings_of(), settings_of("[hold_music]\ndelay = 3.0"))


def test_another_retention_changes_the_logging() -> None:
    assert logging_changed(settings_of(), settings_of("log_retention = 3"))


def test_a_logging_section_changes_the_logging() -> None:
    assert logging_changed(settings_of(), settings_of('[logging.root]\nlevel = "DEBUG"'))


def test_a_free_setting_leaves_the_logging() -> None:
    assert not logging_changed(settings_of(), settings_of("[end_of_turn]\nsettle = 2.0"))


def test_a_kept_voice_keeps_the_running_voice() -> None:
    kept = kept_voice(settings_of(ANOTHER_VOICE), running=settings_of())
    assert not voice_changed(kept, settings_of())


def test_a_kept_voice_keeps_the_other_settings() -> None:
    kept = kept_voice(settings_of(ANOTHER_VOICE, "[end_of_turn]\nsettle = 2.0"), running=settings_of())
    assert kept.end_of_turn.settle == 2.0


def test_a_kept_voice_keeps_the_gain_of_its_channel() -> None:
    kept = kept_voice(settings_of(ANOTHER_VOICE, "[channels.voice]\ngain = 0.5"), running=settings_of())
    assert kept.channels.voice.gain == 0.5


def test_a_value_that_no_longer_holds_is_left_out_and_the_others_of_its_section_are_applied() -> None:
    running = settings_of()
    ducking = running.ducking.model_copy(update={"lowered": 2.0, "drop": 0.3})
    applied = tuned(running, running.model_copy(update={"ducking": ducking})).ducking
    assert (applied.lowered, applied.drop) == (running.ducking.lowered, 0.3)


def test_a_kept_section_is_the_running_one() -> None:
    running = settings_of("[end_of_turn]\nsilence = 0.6")
    assert kept(settings_of("[end_of_turn]\nsilence = 1.0"), running, "end_of_turn").end_of_turn == running.end_of_turn


def test_a_kept_section_leaves_the_other_settings_as_they_are() -> None:
    running = settings_of("[end_of_turn]\nsilence = 0.6")
    assert kept(settings_of("[voice_activity]\nlongest = 20.0"), running, "end_of_turn").voice_activity.longest == 20.0


def test_a_kept_logging_keeps_the_running_logging() -> None:
    kept = kept_logging(settings_of('log_retention = 3\n[logging.root]\nlevel = "DEBUG"'), running=settings_of())
    assert not logging_changed(kept, settings_of())


def assisted_by(adapter: str) -> Settings:
    return Settings.model_validate(
        {"transport": {"adapter": "mumble"}, "assistant": {"adapter": adapter, adapter: {"unanswered_after": 20.0}}}
    )


def test_another_assistant_waits_for_a_restart() -> None:
    running = assisted_by("acp")
    assert tuned(running, assisted_by("another")).assistant == running.assistant


def transported(adapter: str, *allowed: str) -> dict[str, object]:
    return {"transport": {"adapter": adapter, "allowed": list(allowed)}, "assistant": {"acp": {"command": "agent"}}}


def test_a_transport_outside_those_the_bridge_was_launched_for_is_refused() -> None:
    reload = reload_of(transported("mumble", "mumble"), transported("loopback", "loopback"), NO_ENVIRONMENT)
    assert reload.not_allowed == NotAllowed(transport="loopback", allowed=("mumble",))


def test_a_transport_among_those_the_bridge_was_launched_for_is_not_refused() -> None:
    reload = reload_of(transported("mumble", "mumble", "loopback"), transported("loopback", "loopback"), NO_ENVIRONMENT)
    assert reload.not_allowed is None


def test_a_change_of_the_transports_allowed_waits_for_the_next_start() -> None:
    reload = reload_of(transported("mumble", "mumble"), transported("mumble", "mumble", "loopback"), NO_ENVIRONMENT)
    assert reload.restart == ("transport.allowed",)


def test_another_encoder_model_is_taken_at_the_reload() -> None:
    reload = changed("", '[understanding.onnx]\nrevision = "main"')
    assert (reload.applied, reload.restart) == (("understanding.onnx.revision",), ())


def test_another_adapter_of_the_tool_calls_is_taken_at_the_reload() -> None:
    reload = changed("", '[tool_calls]\nadapters = ["dbus"]')
    assert reload.restart == ()


LAMP: Final = '[[tools]]\nalias = "Lamp"\ncommand = "lamp"\n'
LAMP_UNDONE: Final = LAMP + "auto = { on = true, off = true }\nundo = { on = 'off' }\n"


def test_what_the_bridge_runs_by_itself_and_what_undoes_it_are_applied() -> None:
    (lamp,) = changed(LAMP, LAMP_UNDONE).settings.tools
    assert (lamp.auto, lamp.undo) == ({"on": True, "off": True}, {"on": "off"})


def test_what_undoes_a_command_needs_no_restart() -> None:
    assert changed(LAMP, LAMP_UNDONE).restart == ()


def test_the_rest_of_a_tool_needs_a_restart() -> None:
    (lamp,) = changed(LAMP, LAMP_UNDONE.replace('"lamp"', '"other"')).settings.tools
    assert (lamp.command, lamp.undo) == ("lamp", {"on": "off"})


@pytest.mark.parametrize(("before", "after"), [(LAMP, ""), ("", LAMP)])
def test_a_tool_declared_or_removed_needs_a_restart(before: str, after: str) -> None:
    assert changed(before, after).restart == ("tools",)


def test_a_transport_among_those_the_bridge_was_launched_for_is_applied() -> None:
    reload = reload_of(
        transported("mumble", "mumble", "loopback"), transported("loopback", "mumble", "loopback"), NO_ENVIRONMENT
    )
    assert reload.applied == ("transport.adapter",)


def test_a_transport_among_those_the_bridge_was_launched_for_needs_no_restart() -> None:
    reload = reload_of(
        transported("mumble", "mumble", "loopback"), transported("loopback", "mumble", "loopback"), NO_ENVIRONMENT
    )
    assert reload.restart == ()


def test_a_transport_switched_to_keeps_the_transports_allowed_until_the_next_start() -> None:
    reload = reload_of(transported("mumble", "mumble", "loopback"), transported("loopback", "loopback"), NO_ENVIRONMENT)
    assert reload.restart == ("transport.allowed",)


def test_a_transport_outside_those_the_bridge_was_launched_for_is_not_applied() -> None:
    reload = reload_of(transported("mumble", "mumble"), transported("loopback", "loopback"), NO_ENVIRONMENT)
    assert reload.settings.transport.adapter == "mumble"


def loaded_of(*sections: str) -> Loaded:
    file = file_of(AGENT, *sections)
    return Loaded(settings=Settings.model_validate(file), file=file)


def test_a_transport_chosen_replaces_the_one_of_the_file() -> None:
    assert with_transport(loaded_of(), "loopback").settings.transport.adapter == "loopback"


def test_a_transport_chosen_keeps_the_file_as_it_was_read() -> None:
    assert with_transport(loaded_of(), "loopback").file == loaded_of().file


def test_a_transport_chosen_keeps_every_other_setting() -> None:
    assert with_transport(loaded_of("[end_of_turn]\nsettle = 2.0\n"), "loopback").settings.end_of_turn.settle == 2.0
