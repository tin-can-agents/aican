import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from aican.features.control.implementation.sheet_document import sheet_document

if TYPE_CHECKING:
    from aican.features.control.domain.sheet import Sheet


@dataclass(frozen=True, slots=True)
class SheetDirectory:
    directory: Path

    def _path(self, alias: str) -> Path:
        return self.directory / f"{alias}.json"

    def put(self, sheet: Sheet, /) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self._path(sheet.alias)
        descriptor, draft = tempfile.mkstemp(dir=self.directory, prefix=".", suffix=".json")
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            _ = file.write(sheet_document(sheet))
        _ = Path(draft).replace(path)
        return str(path)

    def remove(self, alias: str, /) -> None:
        self._path(alias).unlink(missing_ok=True)
