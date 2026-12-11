from pathlib import Path

from aican_transcriber_faster_whisper.implementation.cuda.libraries import (
    cuda_variables,
    libraries_in,
    locations_of,
    searching,
)


def installed(home: Path) -> str:
    for name in ("cublas", "cudnn", "other"):
        (home / name / "lib").mkdir(parents=True)
    return str(home)


def test_the_location_of_an_installed_package_is_found() -> None:
    assert [Path(location).name for location in locations_of("aican_kernel")] == ["aican_kernel"]


def test_a_package_not_installed_has_no_location() -> None:
    assert locations_of("no_such_package") == ()


def test_a_module_that_is_not_a_package_has_no_location() -> None:
    assert locations_of("anyio.abc._tasks") == ()


def test_the_libraries_whisper_needs_are_found_where_nvidia_is_installed(tmp_path: Path) -> None:
    assert libraries_in([installed(tmp_path)]) == (f"{tmp_path}/cublas/lib", f"{tmp_path}/cudnn/lib")


def test_a_library_not_installed_is_left_out(tmp_path: Path) -> None:
    assert libraries_in([str(tmp_path)]) == ()


def test_the_libraries_come_before_the_path_already_searched() -> None:
    assert searching(("/cublas", "/cudnn"), {"LD_LIBRARY_PATH": "/jack"}) == {"LD_LIBRARY_PATH": "/cublas:/cudnn:/jack"}


def test_the_libraries_are_searched_alone_when_no_path_is() -> None:
    assert searching(("/cublas", "/cudnn"), {}) == {"LD_LIBRARY_PATH": "/cublas:/cudnn"}


def test_without_the_libraries_the_path_already_searched_is_left_alone() -> None:
    assert searching((), {"LD_LIBRARY_PATH": "/jack"}) == {}


def test_the_variables_are_those_of_the_libraries_installed() -> None:
    assert cuda_variables({}) == searching(libraries_in(locations_of("nvidia")), {})
