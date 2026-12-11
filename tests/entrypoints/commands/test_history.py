from pathlib import Path

from click.testing import CliRunner, Result

from aican.entrypoints.command_line import aican


def history_of(home: Path) -> Path:
    return home / "aican" / "history"


def kept(home: Path, *conversations: str) -> None:
    history_of(home).mkdir(parents=True)
    for conversation in conversations:
        _ = (history_of(home) / f"{conversation}.jsonl").write_text("{}\n", encoding="utf-8")


def cleared(home: Path) -> Result:
    return CliRunner().invoke(aican, ["history", "clear"], env={"XDG_STATE_HOME": str(home)})


def test_every_conversation_is_deleted(tmp_path: Path) -> None:
    kept(tmp_path, "a", "b")
    _ = cleared(tmp_path)
    assert list(history_of(tmp_path).iterdir()) == []


def test_how_many_conversations_were_deleted_is_told(tmp_path: Path) -> None:
    kept(tmp_path, "a", "b")
    assert cleared(tmp_path).output == f"deleted 2 conversations from {history_of(tmp_path)}\n"


def test_one_conversation_is_told_as_one(tmp_path: Path) -> None:
    kept(tmp_path, "a")
    assert cleared(tmp_path).output.startswith("deleted 1 conversation from")


def test_without_a_history_nothing_is_deleted(tmp_path: Path) -> None:
    assert cleared(tmp_path).output.startswith("deleted 0 conversations")


def test_a_history_that_cannot_be_deleted_is_told(tmp_path: Path) -> None:
    (history_of(tmp_path) / "a.jsonl").mkdir(parents=True)
    assert cleared(tmp_path).exit_code == 1
