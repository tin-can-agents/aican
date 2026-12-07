from pathlib import Path
from typing import Final

import pytest
from aican_speech_openai.local_server import SCRIPT, LocalServer, served_here

pytestmark = pytest.mark.anyio

START: Final = "start --no-block --owned"


def script(folder: Path, body: str = "") -> Path:
    path = folder / "server.sh"
    _ = path.write_text(f'#!/bin/sh\necho "$@" >> "{folder}/asked"\n{body}\n', encoding="utf-8")
    path.chmod(0o755)
    return path


def asked(folder: Path) -> list[str]:
    log = folder / "asked"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@pytest.mark.parametrize("url", ["http://127.0.0.1:8123/", "http://localhost:8123", "http://[::1]:8123/"])
def test_the_address_the_script_serves_is_here(url: str) -> None:
    assert served_here(url)


@pytest.mark.parametrize("url", ["http://speech:8123/", "http://127.0.0.1:9/", "https://127.0.0.1/"])
def test_another_address_is_not_the_scripts(url: str) -> None:
    assert not served_here(url)


def test_the_script_is_shipped_beside_the_package() -> None:
    assert SCRIPT.is_file()


async def test_a_start_asks_for_a_server_the_bridge_owns_without_waiting_for_it(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path))

    assert await server.start() is None
    assert asked(tmp_path) == [START]


async def test_the_last_holder_releases_a_launched_server(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path))

    async with server.held(launch=True):
        pass

    assert asked(tmp_path) == ["release"]


async def test_a_server_that_was_not_to_launch_is_left_alone(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path))

    async with server.held(launch=False):
        pass

    assert asked(tmp_path) == []


@pytest.mark.parametrize("next_one_launches", [True, False])
async def test_a_server_the_next_instance_uses_is_kept(tmp_path: Path, *, next_one_launches: bool) -> None:
    server = LocalServer(script(tmp_path))
    old, new = server.held(launch=True), server.held(launch=next_one_launches)

    await old.__aenter__()
    await new.__aenter__()
    _ = await old.__aexit__(None, None, None)
    kept = asked(tmp_path)
    _ = await new.__aexit__(None, None, None)

    assert (kept, asked(tmp_path)) == ([], ["release"])


async def test_a_script_that_fails_gives_its_reason(tmp_path: Path) -> None:
    server = LocalServer(script(tmp_path, "echo not installed >&2; exit 1"))

    assert await server.start() == "not installed"


async def test_a_missing_script_gives_its_reason(tmp_path: Path) -> None:
    server = LocalServer(tmp_path / "absent.sh")

    assert "absent.sh" in str(await server.start())


async def test_a_release_that_fails_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    server = LocalServer(script(tmp_path, "echo no bus >&2; exit 1"))

    async with server.held(launch=True):
        pass

    assert "could not be released: no bus" in caplog.text
