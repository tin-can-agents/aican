from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from pathlib import Path

PRIVATE: Final = 0o700


@dataclass(frozen=True, slots=True)
class SavedSession:
    path: Path

    def read(self) -> str | None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        return text.strip() or None

    def write(self, session_id: str) -> None:
        self.path.parent.mkdir(mode=PRIVATE, parents=True, exist_ok=True)
        _ = self.path.write_text(f"{session_id}\n", encoding="utf-8")

    def forget(self) -> None:
        self.path.unlink(missing_ok=True)
