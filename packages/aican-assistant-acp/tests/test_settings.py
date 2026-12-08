from pathlib import Path
from typing import cast

from aican_assistant_acp.settings import AcpSettings


def test_the_agent_works_in_the_directory_the_bridge_started_in_by_default() -> None:
    assert AcpSettings.model_validate({"command": "agent"}).directory == Path.cwd()


def test_the_arguments_and_the_directory_are_read_from_the_settings_file() -> None:
    settings = AcpSettings.model_validate({"command": "npx", "args": ["agent@1.0.0"], "directory": "/work"})
    assert (settings.args, settings.directory) == (("agent@1.0.0",), Path("/work"))


def test_the_schema_gives_no_directory_of_the_machine_it_is_generated_on() -> None:
    properties = cast("dict[str, dict[str, object]]", AcpSettings.model_json_schema()["properties"])
    assert properties["directory"]["default"] == "the directory the bridge started in"
