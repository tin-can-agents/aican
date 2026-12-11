from pathlib import Path

from aican.features.control.abilities.describe_tools.implementation.sheet_directory import SheetDirectory
from aican.features.control.domain.action import Argv
from aican.features.control.domain.sheet import NO_HINTS, NO_INPUT, Command, Sheet, listed
from aican.features.control.implementation.sheet_document import sheet_document

CREATE = Command(
    name="pr.create",
    title="pr create",
    description="Create one",
    action=Argv(argv=("/usr/bin/gh", "pr")),
    input_schema=NO_INPUT,
    hints=NO_HINTS,
)
SHEET = Sheet(alias="VLC", source="cobra", tried=(listed("cobra", (CREATE,)),), commands=(CREATE,))


def test_a_sheet_is_put_in_its_directory_under_its_alias(tmp_path: Path) -> None:
    where = SheetDirectory(tmp_path / "sheets").put(SHEET)
    assert (where, Path(where).read_text(encoding="utf-8")) == (
        str(tmp_path / "sheets" / "VLC.json"),
        sheet_document(SHEET),
    )


def test_a_new_sheet_replaces_the_old_one_and_leaves_no_draft(tmp_path: Path) -> None:
    shelf = SheetDirectory(tmp_path)
    _ = shelf.put(SHEET)
    _ = shelf.put(Sheet(alias="VLC", source="cobra", tried=(), commands=(CREATE,)))
    assert [path.name for path in tmp_path.iterdir()] == ["VLC.json"]


def test_a_removed_sheet_is_gone(tmp_path: Path) -> None:
    shelf = SheetDirectory(tmp_path)
    _ = shelf.put(SHEET)
    shelf.remove("VLC")
    assert list(tmp_path.iterdir()) == []


def test_removing_a_sheet_that_does_not_exist_changes_nothing(tmp_path: Path) -> None:
    SheetDirectory(tmp_path).remove("VLC")
    assert list(tmp_path.iterdir()) == []
