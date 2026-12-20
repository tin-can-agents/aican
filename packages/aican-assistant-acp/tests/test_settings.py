from pathlib import Path
from typing import cast

import pytest
from aican_assistant_acp.settings import AcpSettings
from pydantic import ValidationError


def test_the_agent_works_in_the_directory_the_bridge_started_in_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).directory == Path.cwd()


def test_the_arguments_and_the_directory_are_read_from_the_settings_file() -> None:
    settings = AcpSettings.model_validate({"command": "npx", "args": ["agent@1.0.0"], "directory": "/work"})
    assert (settings.args, settings.directory) == (("agent@1.0.0",), Path("/work"))


def test_the_schema_gives_no_directory_of_the_machine_it_is_generated_on() -> None:
    properties = cast("dict[str, dict[str, object]]", AcpSettings.model_json_schema()["properties"])
    assert properties["directory"]["default"] == "the directory the bridge started in"


def test_no_session_file_is_chosen_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).chosen_session_file is None


def test_a_session_file_under_the_home_directory_is_expanded() -> None:
    settings = AcpSettings.model_validate({"command": "agent", "session_file": "~/session"})
    assert settings.chosen_session_file == Path.home() / "session"


def test_the_schema_gives_no_state_directory_of_the_machine_it_is_generated_on() -> None:
    properties = cast("dict[str, dict[str, object]]", AcpSettings.model_json_schema()["properties"])
    assert properties["session_file"]["default"] == "~/.local/state/aican/acp-session"


def test_the_hints_of_the_bridge_s_own_tools_are_read_from_the_settings_file() -> None:
    settings = AcpSettings.model_validate({"command": "agent", "tool_meta": {"anthropic/alwaysLoad": True}})
    assert settings.tool_meta == {"anthropic/alwaysLoad": True}


def test_a_command_of_the_main_agent_may_run_in_the_foreground_for_three_seconds_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).foreground_limit == 3.0


def test_no_limit_on_the_foreground_may_be_set() -> None:
    assert AcpSettings.model_validate({"command": "agent", "foreground_limit": 0}).foreground_limit == 0.0


def test_a_negative_limit_on_the_foreground_is_refused() -> None:
    with pytest.raises(ValueError, match="foreground_limit"):
        _ = AcpSettings.model_validate({"command": "agent", "foreground_limit": -1.0})


def test_the_agent_inherits_the_runtime_directory_and_the_display_of_the_bridge_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).inherited == ("XDG_RUNTIME_DIR", "DISPLAY")


def test_the_variables_the_agent_inherits_are_read_from_the_settings_file() -> None:
    settings = AcpSettings.model_validate({"command": "agent", "inherited": ["GPG_TTY"]})
    assert settings.inherited == ("GPG_TTY",)


def test_the_agent_session_gets_no_meta_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).session_meta == {}


def test_the_meta_of_the_agent_session_is_read_as_it_is_from_the_settings_file() -> None:
    table = {"com.example/compaction": {"enabled": True, "window": 200000}}
    assert AcpSettings.model_validate({"command": "agent", "session_meta": table}).session_meta == table


def test_the_former_settings_of_the_agent_session_are_refused() -> None:
    with pytest.raises(ValidationError, match="settings"):
        _ = AcpSettings.model_validate({"command": "agent", "settings": {"autoCompactEnabled": True}})


def test_a_key_of_the_meta_of_the_session_that_names_a_parameter_of_its_requests_is_refused() -> None:
    with pytest.raises(ValidationError, match="system_prompt"):
        _ = AcpSettings.model_validate({"command": "agent", "session_meta": {"system_prompt": "Be brief."}})


def test_an_agent_that_dies_while_its_session_opens_is_launched_twice_more_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).relaunches == 2


def test_an_agent_that_died_is_launched_again_after_a_second_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).relaunch_after == 1.0


def test_a_negative_number_of_relaunches_is_refused() -> None:
    with pytest.raises(ValueError, match="relaunches"):
        _ = AcpSettings.model_validate({"command": "agent", "relaunches": -1})


def test_a_turn_is_reminded_when_it_writes_more_than_three_times_what_it_says_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).unsaid_ratio == 3


def test_a_turn_that_writes_up_to_120_characters_beside_what_it_says_is_not_reminded_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).unsaid_floor == 120


def test_a_ratio_of_text_unsaid_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="unsaid_ratio"):
        _ = AcpSettings.model_validate({"command": "agent", "unsaid_ratio": 0})


def test_a_negative_floor_of_text_unsaid_is_refused() -> None:
    with pytest.raises(ValueError, match="unsaid_floor"):
        _ = AcpSettings.model_validate({"command": "agent", "unsaid_floor": -1})
