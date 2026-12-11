from importlib.util import find_spec
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

    from aican_kernel.launches import Environment

NVIDIA: Final = "nvidia"
NEEDED: Final = ("cublas", "cudnn")
SEARCHED: Final = "LD_LIBRARY_PATH"


def locations_of(package: str) -> tuple[str, ...]:
    spec = find_spec(package)
    return tuple((None if spec is None else spec.submodule_search_locations) or ())


def libraries_in(locations: Iterable[str]) -> tuple[str, ...]:
    folders = (Path(location) / name / "lib" for location in locations for name in NEEDED)
    return tuple(str(folder) for folder in folders if folder.is_dir())


def searching(libraries: tuple[str, ...], environment: Environment) -> Environment:
    if not libraries:
        return {}
    return {SEARCHED: ":".join((*libraries, *filter(None, (environment.get(SEARCHED),))))}


def cuda_variables(environment: Environment, /) -> Environment:
    return searching(libraries_in(locations_of(NVIDIA)), environment)
