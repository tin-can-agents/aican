import os
import stat
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import tomlkit

if TYPE_CHECKING:
    from collections.abc import MutableMapping

TRANSPORT: Final = "transport"
ADAPTER: Final = "adapter"
OWNER_READS_AND_WRITES: Final = 0o600


def naming_the_transport(document: str, name: str) -> str:
    parsed = tomlkit.parse(document)
    table = cast("MutableMapping[str, object]", parsed.setdefault(TRANSPORT, tomlkit.table()))
    table[ADAPTER] = name
    return parsed.as_string()


def _mode_of(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode) if path.exists() else OWNER_READS_AND_WRITES


def _document_of(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def transport_written(path: Path, name: str) -> None:
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    document = naming_the_transport(_document_of(target), name)
    descriptor, draft = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".toml")
    os.fchmod(descriptor, _mode_of(target))
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        _ = file.write(document)
    _ = Path(draft).replace(target)
