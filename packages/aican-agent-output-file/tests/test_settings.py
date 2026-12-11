from pathlib import Path

from aican_agent_output_file.settings import FileSettings


def test_the_file_may_start_from_the_home_directory() -> None:
    assert FileSettings.model_validate({"path": "~/said.jsonl"}).path == Path.home() / "said.jsonl"
