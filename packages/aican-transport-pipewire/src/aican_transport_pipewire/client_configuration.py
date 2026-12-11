import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Generator

SHIPPED: Final = Path("/usr/share/pipewire/jack.conf")
VARIABLE: Final = "PIPEWIRE_CONFIG_NAME"
_SECTION: Final = "jack.properties = {"
_PROPERTIES: Final = ("node.always-process = false", "jack.default-as-system = true")


def adapted(shipped: str, group: str) -> str:
    if _SECTION not in shipped:
        message = f"PipeWire's JACK configuration holds no `{_SECTION}`"
        raise OSError(message)
    return shipped.replace(_SECTION, "\n    ".join((_SECTION, *_PROPERTIES, f"node.group = {group}")), 1)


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
        _ = private.write_text(adapted(configuration, private.parent.name), encoding="utf-8")
        before = os.environ.get(VARIABLE)
        os.environ[VARIABLE] = str(private)
        try:
            yield
        finally:
            _restore(before)
