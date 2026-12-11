import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final

from aican_transport_pipewire.domain.configuration import SectionMissing, adapted

if TYPE_CHECKING:
    from collections.abc import Generator

SHIPPED: Final = Path("/usr/share/pipewire/jack.conf")
VARIABLE: Final = "PIPEWIRE_CONFIG_NAME"


def _adapted(shipped: str, group: str) -> str:
    match adapted(shipped, group):
        case SectionMissing(section=section):
            message = f"PipeWire's JACK configuration holds no `{section}`"
            raise OSError(message)
        case text:
            return text


def _restore(before: str | None) -> None:
    if before is None:
        del os.environ[VARIABLE]
    else:
        os.environ[VARIABLE] = before


@contextmanager
def private_configuration(shipped: Path) -> Generator[None]:
    configuration = shipped.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="aican-jack-") as directory:
        private = Path(directory) / "jack.conf"
        _ = private.write_text(_adapted(configuration, private.parent.name), encoding="utf-8")
        before = os.environ.get(VARIABLE)
        os.environ[VARIABLE] = str(private)
        try:
            yield
        finally:
            _restore(before)
