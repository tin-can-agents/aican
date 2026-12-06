import tomllib
from pathlib import Path
from typing import Final, cast

import pytest
from aican_kernel.problems import Category, Problem
from pydantic import JsonValue

from aican.configuration.sections import (
    OWNED,
    Refused,
    load_settings,
    overlaid,
    problems_of,
    report,
    settings_schema,
    validated,
)
from aican.configuration.settings import Settings

MUMBLE: Final = """
[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
speaker_certificate_hash = "6f0b58787b96ff978ba512c74a1c3ca4aabab441"
"""
TWO_WRONG_SECTIONS: Final = MUMBLE + "[voice_activity]\nbarge_in = 'soon'\n[echo_filter]\nlikeness = 2.0\n"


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
    assert list(refused(TWO_WRONG_SECTIONS).problems) == ["voice_activity", "echo_filter"]


def test_a_problem_names_the_key_it_is_about() -> None:
    assert [each.detail for each in refused(TWO_WRONG_SECTIONS).problems["echo_filter"]] == [
        "echo_filter.rapidfuzz.likeness"
    ]


def test_a_missing_section_the_bridge_needs_is_reported() -> None:
    assert refused("").problems == {"transport": (problem("transport", "Field required"),)}


def test_a_section_the_bridge_does_not_know_is_reported_at_the_root() -> None:
    assert refused(MUMBLE + "[mystery]\nkey = 1\n").problems == {
        "settings": (problem("mystery", "not a section of the settings"),)
    }


def test_a_problem_leaves_the_value_out() -> None:
    assert "hunter2" not in report(refused(MUMBLE + "[voice_activity]\nbarge_in = 'hunter2'\n"))


def test_the_report_lists_the_problems_section_by_section() -> None:
    assert report(refused(TWO_WRONG_SECTIONS)).splitlines()[::2] == [
        "[voice_activity]",
        "[echo_filter]",
    ]


def test_the_environment_wins_over_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AICAN_TRANSPORT__MUMBLE__HOST", "env.example.org")
    settings = validated(file_of(MUMBLE))
    assert isinstance(settings, Settings)
    assert settings.transport.mumble.host == "env.example.org"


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


def test_the_schema_assembles_the_schema_of_every_section() -> None:
    assert list(_properties(settings_schema())) == list(Settings.model_fields)


def test_the_schema_of_a_section_is_its_owners() -> None:
    owner = next(each for each in OWNED if each.name == "voice_activity")
    assert _properties(settings_schema())["voice_activity"] == {
        key: value for key, value in owner.schema.items() if key not in {"$defs", "title"}
    }


def test_the_schema_gathers_the_definitions_of_every_section() -> None:
    definitions = cast("dict[str, JsonValue]", settings_schema()["$defs"])
    assert {"MumbleSettings", "SileroSettings", "ClaudeCodePhrasingSettings"} <= definitions.keys()


def test_the_schema_requires_the_sections_that_must_be_given() -> None:
    assert settings_schema()["required"] == ["transport"]


def test_the_schema_refuses_a_section_it_does_not_know() -> None:
    assert settings_schema()["additionalProperties"] is False


def test_every_section_is_checked_when_none_is_wrong() -> None:
    assert problems_of(file_of(MUMBLE)) == {}
