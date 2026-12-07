import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Generator

SHIPPED: Final = Path("/usr/share/pipewire/jack.conf")
VARIABLE: Final = "PIPEWIRE_CONFIG_NAME"
_SECTION: Final = "context.properties = {"
_PROPERTY: Final = "loop.cancel = false"
_JACK_SECTION: Final = "jack.properties = {"
_JACK_PROPERTY: Final = "jack.default-as-system = true"


def _added(configuration: str, section: str, line: str) -> str:
    if section not in configuration:
        message = f"PipeWire's JACK configuration holds no `{section}`"
        raise OSError(message)
    return configuration.replace(section, f"{section}\n    {line}", 1)


def adapted(shipped: str) -> str:
    return _added(_added(shipped, _SECTION, _PROPERTY), _JACK_SECTION, _JACK_PROPERTY)


def _restore(before: str | None) -> None:
    if before is None:
        del os.environ[VARIABLE]
    else:
        os.environ[VARIABLE] = before


@contextmanager
def private_configuration(shipped: Path) -> Generator[None]:
    text = adapted(shipped.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="aican-jack-") as directory:
        private = Path(directory) / "jack.conf"
        _ = private.write_text(text, encoding="utf-8")
        before = os.environ.get(VARIABLE)
        os.environ[VARIABLE] = str(private)
        try:
            yield
        finally:
            _restore(before)
