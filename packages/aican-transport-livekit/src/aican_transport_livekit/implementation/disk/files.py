import os
import tempfile
from pathlib import Path

from platformdirs import user_state_path


def kept(path: Path | None, name: str) -> Path:
    return path or user_state_path("aican") / "livekit" / name


def write_private(path: Path, content: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, draft = tempfile.mkstemp(dir=path.parent, prefix=".")
    with os.fdopen(descriptor, "wb") as file:
        _ = file.write(content)
    _ = Path(draft).replace(path)
