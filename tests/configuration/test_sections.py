import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Final, cast

import pytest
from aican_kernel.discovery import Unfit
from aican_kernel.problems import Category, Problem
from aican_transport.settings import SCHEMA as TRANSPORT_SCHEMA
from pydantic import JsonValue

from aican.configuration.sections import (
    ADAPTED,
    OWNED,
    Refused,
    adapter_sections,
    chosen_adapters,
    load_settings,
    overlaid,
    problems_of,
    report,
    validated,
)
from aican.configuration.settings import Settings

MUMBLE: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
TWO_WRONG_SECTIONS: Final = MUMBLE + "[voice_activity]\nbarge_in = 'soon'\n[tool_sound]\nheld = 0.0\n"


def file_of(text: str) -> dict[str, object]:
    return tomllib.loads(text)


def refused(text: str) -> Refused:
    outcome = validated(file_of(text))
    assert isinstance(outcome, Refused)
    return outcome


def problem(detail: str, message: str) -> Problem:
    return Problem(category=Category.COULD_NOT_START, message=message, detail=detail)


def test_a_valid_file_gives_the_settings() -> None:
    assert isinstance(validated(file_of(MUMBLE)), Settings)


def test_every_section_that_is_wrong_is_reported_at_once() -> None:
    assert list(refused(TWO_WRONG_SECTIONS).problems) == ["voice_activity", "tool_sound"]


def test_a_problem_names_the_key_it_is_about() -> None:
    assert [each.detail for each in refused(TWO_WRONG_SECTIONS).problems["tool_sound"]] == ["tool_sound.held"]


def test_a_missing_section_the_bridge_needs_is_reported() -> None:
    assert refused("").problems["transport"] == (problem("transport", "Field required"),)


def test_the_default_assistant_without_its_command_is_reported() -> None:
    assert refused("").problems["assistant"] == (problem("acp.command", "Field required"),)


def test_a_section_the_bridge_does_not_know_is_reported_at_the_root() -> None:
    assert refused(MUMBLE + "[mystery]\nkey = 1\n").problems == {
        "settings": (problem("mystery", "not a section of the settings"),)
    }


def test_a_transport_adapter_nobody_registered_is_reported_with_those_that_are() -> None:
    wrong = refused(MUMBLE.replace('adapter = "mumble"', 'adapter = "discord"')).problems["transport"]
    assert wrong == (
        problem("adapter", "no adapter named discord is installed; installed: livekit, loopback, mumble, pipewire"),
    )


def test_the_problems_of_the_adapters_table_come_from_the_adapter() -> None:
    wrong = refused(MUMBLE.replace('password = "secret"\n', "")).problems["transport"]
    assert wrong == (problem("mumble.password", "Field required"),)


def test_the_table_of_a_transport_adapter_not_chosen_is_reported() -> None:
    wrong = refused(MUMBLE + "[transport.discord]\ntoken = 'x'\n").problems["transport"]
    assert wrong == (problem("discord", "not a section of the adapter chosen, mumble"),)


def test_a_transport_without_an_adapter_is_reported_once() -> None:
    assert refused("[transport]\nlistened = []\n").problems["transport"] == (
        problem("transport.adapter", "Field required"),
    )


def allowing(*adapters: str) -> str:
    listed = ", ".join(f'"{adapter}"' for adapter in adapters)
    return MUMBLE.replace('adapter = "mumble"', f'adapter = "mumble"\nallowed = [{listed}]')


def test_the_table_of_a_transport_allowed_is_not_refused() -> None:
    assert isinstance(validated(file_of(allowing("mumble", "loopback") + "[transport.loopback]\n")), Settings)


def test_a_transport_allowed_that_nobody_registered_is_reported() -> None:
    wrong = refused(allowing("mumble", "discord")).problems["transport"]
    assert wrong == (
        problem("allowed", "no adapter named discord is installed; installed: livekit, loopback, mumble, pipewire"),
    )


def test_the_table_of_a_transport_neither_chosen_nor_allowed_names_the_one_chosen() -> None:
    wrong = refused(allowing("loopback", "mumble") + "[transport.discord]\ntoken = 'x'\n").problems["transport"]
    assert wrong == (problem("discord", "not a section of the adapter chosen, mumble"),)


def test_a_transport_chosen_outside_those_allowed_is_reported() -> None:
    assert list(refused(allowing("loopback")).problems) == ["transport"]


def test_a_problem_leaves_the_value_out() -> None:
    assert "hunter2" not in report(refused(MUMBLE + "[voice_activity]\nbarge_in = 'hunter2'\n"))


def test_the_report_lists_the_problems_section_by_section() -> None:
    assert report(refused(TWO_WRONG_SECTIONS)).splitlines()[::2] == [
        "[voice_activity]",
        "[tool_sound]",
    ]


def test_the_environment_wins_over_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__MUMBLE__HOST", "env.example.org")
    settings = validated(file_of(MUMBLE))
    assert isinstance(settings, Settings)
    assert settings.transport.tables()["mumble"] == {
        "host": "env.example.org",
        "password": "secret",
        "server_certificate": "/etc/aican/server.pem",
    }


def test_the_environment_reaches_the_problems_of_its_section(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_VOICE_ACTIVITY__BARGE_IN", "soon")
    assert list(refused(MUMBLE).problems) == ["voice_activity"]


def test_a_value_laid_over_a_table_keeps_the_rest_of_the_table() -> None:
    assert overlaid({"a": {"b": 1, "c": 2}, "d": 3}, {"a": {"b": 4}}) == {"a": {"b": 4, "c": 2}, "d": 3}


def test_a_value_laid_over_a_value_replaces_it() -> None:
    assert overlaid({"a": {"b": 1}}, {"a": 2}) == {"a": 2}


def test_a_wrong_file_stops_the_start_with_its_report(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    _ = path.write_text(TWO_WRONG_SECTIONS, encoding="utf-8")
    with pytest.raises(SystemExit, match=r"refused, so nothing started:\n\[voice_activity\]"):
        _ = load_settings(path)


def test_each_section_of_the_settings_has_its_owner() -> None:
    assert [each.name for each in OWNED] == list(Settings.model_fields)


def test_only_the_transport_must_be_given() -> None:
    assert [each.name for each in OWNED if each.required] == ["transport"]


def _properties(schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return cast("dict[str, JsonValue]", schema["properties"])


def test_the_schema_assembles_the_schema_of_every_section(schema: dict[str, JsonValue]) -> None:
    assert list(_properties(schema)) == list(Settings.model_fields)


def test_the_schema_of_a_section_is_its_owners(schema: dict[str, JsonValue]) -> None:
    owner = next(each for each in OWNED if each.name == "voice_activity")
    assert _properties(schema)["voice_activity"] == {
        key: value for key, value in owner.schema.items() if key not in {"$defs", "title"}
    }


def test_the_schema_gathers_the_definitions_of_every_section(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, JsonValue]", schema["$defs"])
    assert {"TransportSettings", "VoiceActivitySettings", "AcknowledgementSettings"} <= definitions.keys()


def _properties_of(schema: dict[str, JsonValue], definition: str) -> dict[str, JsonValue]:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    return cast("dict[str, JsonValue]", definitions[definition]["properties"])


@pytest.mark.parametrize(
    ("definition", "adapter"),
    [
        ("VoiceActivitySettings", "silero"),
        ("EndOfTurnSettings", "smart_turn"),
        ("EndOfTurnSettings", "silence"),
        ("SpeechRecognitionSettings", "faster_whisper"),
    ],
)
def test_the_schema_holds_the_table_of_every_adapter_installed(
    schema: dict[str, JsonValue], definition: str, adapter: str
) -> None:
    assert adapter in _properties_of(schema, definition)


def _transport_properties(schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    return cast("dict[str, JsonValue]", definitions["TransportSettings"]["properties"])


def test_the_schema_of_the_transport_holds_the_keys_every_transport_shares(schema: dict[str, JsonValue]) -> None:
    assert {"adapter", "allowed", "distrusted"} <= _transport_properties(schema).keys()


def test_the_schema_of_a_transports_table_holds_the_keys_every_transport_shares(schema: dict[str, JsonValue]) -> None:
    mumble = cast("dict[str, dict[str, JsonValue]]", _transport_properties(schema)["mumble"])
    assert {"listened", "reference_delay"} <= mumble["properties"].keys()


def _described_by_the_contract(key: str) -> object:
    properties = cast("dict[str, dict[str, object]]", TRANSPORT_SCHEMA["properties"])
    return properties[key]["description"]


def test_the_schema_describes_the_transport_adapter_as_its_contract_does(schema: dict[str, JsonValue]) -> None:
    adapter = cast("dict[str, JsonValue]", _transport_properties(schema)["adapter"])
    assert adapter["description"] == _described_by_the_contract("adapter")


def test_the_schema_of_the_transport_holds_the_section_of_every_adapter_installed(schema: dict[str, JsonValue]) -> None:
    assert {"mumble", "loopback"} <= _transport_properties(schema).keys()


def test_the_schema_of_an_adapters_section_is_its_own(schema: dict[str, JsonValue]) -> None:
    mumble = cast("dict[str, dict[str, JsonValue]]", _transport_properties(schema)["mumble"])
    assert "host" in mumble["properties"]


def test_the_schema_requires_the_sections_that_must_be_given(schema: dict[str, JsonValue]) -> None:
    assert schema["required"] == ["transport"]


def test_the_schema_refuses_a_section_it_does_not_know(schema: dict[str, JsonValue]) -> None:
    assert schema["additionalProperties"] is False


def test_every_section_is_checked_when_none_is_wrong() -> None:
    assert problems_of(file_of(MUMBLE)) == {}


def test_the_adapter_of_a_section_checks_its_own_table() -> None:
    assert refused(MUMBLE + '[tool_sound.pipewire]\nsink = ""\nvolume = 1\n').problems["tool_sound"] == (
        problem("pipewire.sink", "String should have at least 1 character"),
        problem("pipewire.volume", "Extra inputs are not permitted"),
    )


def test_a_table_of_an_adapter_the_section_did_not_choose_is_reported() -> None:
    wrong = refused(MUMBLE + '[tool_sound.none]\nsink = "call"\n').problems["tool_sound"]
    assert wrong[0] == problem("none", "not a section of the adapter chosen, pipewire")


def test_an_adapter_that_is_not_installed_is_reported_with_the_ones_that_are() -> None:
    wrong = refused(MUMBLE + '[tool_sound]\nadapter = "no-such-adapter"\n').problems["tool_sound"]
    assert wrong == (problem("adapter", "no adapter named no-such-adapter is installed; installed: none, pipewire"),)


def test_a_table_of_the_adapter_that_is_not_a_table_is_reported() -> None:
    assert refused(MUMBLE + "[tool_sound]\npipewire = 3\n").problems["tool_sound"] == (
        problem("pipewire", "must be a table"),
    )


def test_each_adapter_a_section_lists_checks_its_own_table() -> None:
    wrong = refused(MUMBLE + "[tool_launch.gio]\ntimeout = 0\n[tool_launch.setsid]\nfork = true\n")
    assert [each.detail for each in wrong.problems["tool_launch"]] == ["gio.timeout", "setsid.fork"]


def test_a_table_of_an_adapter_a_list_leaves_out_is_still_checked() -> None:
    wrong = refused(MUMBLE + '[tool_launch]\nadapters = ["gio"]\n[tool_launch.setsid]\ntimeout = 0\n')
    assert [each.detail for each in wrong.problems["tool_launch"]] == ["setsid.timeout"]


def test_a_table_of_an_adapter_a_list_leaves_out_is_taken() -> None:
    listed = MUMBLE + '[tool_launch]\nadapters = ["gio"]\n[tool_launch.setsid]\ntimeout = 2.0\n'
    assert isinstance(validated(file_of(listed)), Settings)


def test_a_listed_adapter_that_is_not_installed_is_reported_with_the_ones_that_are() -> None:
    wrong = refused(MUMBLE + '[tool_launch]\nadapters = ["gio", "rocket"]\n').problems["tool_launch"]
    assert wrong == (problem("adapters", "no adapter named rocket is installed; installed: gio, setsid"),)


def test_a_table_of_no_installed_adapter_is_reported_beside_a_list() -> None:
    wrong = refused(MUMBLE + "[tool_launch.rocket]\nfuel = 1\n").problems["tool_launch"]
    assert wrong == (problem("rocket", "no adapter named rocket is installed; installed: gio, setsid"),)


def test_an_adapter_listed_twice_is_reported() -> None:
    wrong = refused(MUMBLE + '[tool_launch]\nadapters = ["gio", "gio"]\n').problems["tool_launch"]
    assert wrong == (problem("tool_launch.adapters", "Value error, an adapter is listed twice"),)


def test_an_adapter_that_does_not_fill_its_step_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def unfit_of(name: str) -> Unfit:
        return Unfit(name=name, value="somewhere:Anything")

    unfit = replace(ADAPTED["tool_sound"][0], find=unfit_of)
    monkeypatch.setitem(ADAPTED, "tool_sound", (unfit,))
    wrong = refused(MUMBLE).problems["tool_sound"]
    assert wrong == (problem("adapter", "pipewire is registered as somewhere:Anything, which does not fill this step"),)


def test_the_environment_reaches_the_table_of_an_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TOOL_SOUND__PIPEWIRE__SINK", "call")
    settings = validated(file_of(MUMBLE))
    assert isinstance(settings, Settings)
    assert settings.tool_sound.tables() == {"pipewire": {"sink": "call"}}


def test_the_schema_of_a_step_documents_every_adapter_installed(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    assert sorted(cast("dict[str, JsonValue]", definitions["ToolSoundSettings"]["properties"])) == [
        "adapter",
        "held",
        "none",
        "pipewire",
    ]


def test_the_adapter_of_the_speech_synthesis_checks_its_own_table() -> None:
    wrong = refused(MUMBLE + "[speech_synthesis.openai]\nvolume = 1\n").problems["speech_synthesis"]
    assert wrong == (problem("openai.volume", "Extra inputs are not permitted"),)


def test_a_problem_of_the_whole_table_of_the_speech_adapter_names_the_table() -> None:
    wrong = refused(MUMBLE + "[speech_synthesis.openai]\nconnect_timeout = 200.0\n").problems["speech_synthesis"]
    assert wrong == (problem("openai", "Value error, connect_timeout must not exceed timeout"),)


def test_a_speech_adapter_that_is_not_installed_is_reported_with_the_ones_that_are() -> None:
    wrong = refused(MUMBLE + '[speech_synthesis]\nadapter = "no-such-adapter"\n').problems["speech_synthesis"]
    assert wrong == (problem("adapter", "no adapter named no-such-adapter is installed; installed: openai"),)


def test_the_schema_of_the_channels_documents_the_effects_of_the_voice(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    assert sorted(cast("dict[str, JsonValue]", definitions["EffectsSettings"]["properties"])) == ["adapter", "ffmpeg"]


def test_the_schema_of_the_speech_synthesis_documents_its_adapter(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    assert sorted(cast("dict[str, JsonValue]", definitions["SpeechSynthesisSettings"]["properties"])) == [
        "adapter",
        "cache_directory",
        "openai",
    ]


def test_the_table_of_the_hold_music_adapter_is_checked_by_the_adapter() -> None:
    wrong = refused(MUMBLE + '[hold_music]\nadapter = "folder"\n[hold_music.folder]\ndirectories = []\n')
    assert wrong.problems["hold_music"] == (
        problem("folder.directories", "Tuple should have at least 1 item after validation, not 0"),
    )


def test_the_table_of_the_startup_music_adapter_is_checked_by_the_adapter() -> None:
    wrong = refused(MUMBLE + '[hold_music.startup]\nadapter = "folder"\n')
    assert wrong.problems["hold_music"] == (problem("startup.folder.directories", "Field required"),)


def test_a_startup_music_adapter_that_is_not_installed_is_reported_with_the_ones_that_are() -> None:
    wrong = refused(MUMBLE + '[hold_music.startup]\nadapter = "no-such-adapter"\n').problems["hold_music"]
    assert wrong == (
        problem(
            "startup.adapter",
            "no adapter named no-such-adapter is installed; installed: file, folder, none, playlist, stream, subsonic",
        ),
    )


def test_the_hold_music_plays_the_file_shipped_by_default_without_a_table() -> None:
    assert problems_of(file_of(MUMBLE + "[hold_music]\nfade_in = 0.5")) == {}


def test_the_clips_source_is_checked_by_its_adapter() -> None:
    wrong = refused(MUMBLE + "[clips.source.folder]\ndirectories = []\n")
    assert wrong.problems["clips"] == (
        problem("source.folder.directories", "Tuple should have at least 1 item after validation, not 0"),
    )


def test_the_schema_of_the_hold_music_documents_every_adapter_installed(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    assert sorted(cast("dict[str, JsonValue]", definitions["HoldMusicSettings"]["properties"])) == [
        "adapter",
        "delay",
        "fade_in",
        "fade_out",
        "file",
        "folder",
        "mode",
        "none",
        "playlist",
        "repeat",
        "startup",
        "stream",
        "subsonic",
    ]


def test_the_schema_of_the_startup_music_documents_every_adapter_installed(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    assert sorted(cast("dict[str, JsonValue]", definitions["StartupMusicSettings"]["properties"])) == [
        "adapter",
        "file",
        "folder",
        "mode",
        "none",
        "playlist",
        "repeat",
        "stream",
        "subsonic",
    ]


def test_the_schema_of_the_clips_source_documents_every_adapter_installed(schema: dict[str, JsonValue]) -> None:
    definitions = cast("dict[str, dict[str, JsonValue]]", schema["$defs"])
    assert "folder" in cast("dict[str, JsonValue]", definitions["ClipsSourceSettings"]["properties"])


def test_a_command_of_an_adapter_is_handed_the_table_of_its_adapter_in_each_section_of_its_port() -> None:
    text = MUMBLE + '[speech_recognition.faster_whisper]\nmodel = "small"\n'
    assert adapter_sections(file_of(text), "transcriber", "faster_whisper") == {
        "speech_recognition": {"model": "small"}
    }


def test_a_section_reached_within_another_is_named_by_its_path() -> None:
    text = MUMBLE + '[clips.source]\nadapter = "folder"\n[clips.source.folder]\ndirectories = ["/srv/clips"]\n'
    assert adapter_sections(file_of(text), "audio_source", "folder") == {
        "clips.source": {"directories": ["/srv/clips"]}
    }


def test_a_command_of_an_adapter_without_a_table_is_handed_nothing() -> None:
    assert adapter_sections(file_of(MUMBLE), "transcriber", "faster_whisper") == {}


def test_a_command_of_an_adapter_is_refused_settings_that_are_wrong() -> None:
    assert isinstance(adapter_sections(file_of(TWO_WRONG_SECTIONS), "transcriber", "faster_whisper"), Refused)


def test_the_adapters_chosen_are_named_after_their_port() -> None:
    chosen = chosen_adapters(file_of(MUMBLE))
    assert isinstance(chosen, frozenset)
    assert {"transport.mumble", "assistant.acp", "transcriber.faster_whisper"} <= chosen


def test_an_adapter_that_takes_over_from_another_is_among_those_chosen() -> None:
    chosen = chosen_adapters(file_of(MUMBLE + '[acknowledgement]\nadapter = "claude_code"\nfallback = "router"\n'))
    assert isinstance(chosen, frozenset)
    assert {"acknowledgement.claude_code", "acknowledgement.router"} <= chosen


def transports_chosen(text: str) -> frozenset[str] | Refused:
    chosen = chosen_adapters(file_of(text))
    if isinstance(chosen, Refused):
        return chosen
    return frozenset(name for name in chosen if name.startswith("transport."))


def test_every_transport_allowed_is_among_the_adapters_chosen() -> None:
    assert transports_chosen(allowing("mumble", "pipewire")) == {"transport.mumble", "transport.pipewire"}


def test_without_a_list_only_the_transport_chosen_is_allowed() -> None:
    assert transports_chosen(MUMBLE) == {"transport.mumble"}


def test_no_adapter_is_chosen_when_the_transport_is_outside_those_allowed() -> None:
    assert isinstance(chosen_adapters(file_of(allowing("pipewire"))), Refused)


def test_the_adapters_chosen_are_known_before_they_judge_their_own_settings() -> None:
    assert not isinstance(chosen_adapters(file_of(MUMBLE + "[transport.mumble.extra]\n")), Refused)


def test_no_adapter_is_chosen_by_a_section_the_core_refuses() -> None:
    assert isinstance(chosen_adapters(file_of(MUMBLE + "[voice_activity]\nbarge_in = 'soon'\n")), Refused)
