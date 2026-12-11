import logging
import math
import os
import signal
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_kernel.events import Event, Reloaded
from anyio.streams.memory import MemoryObjectSendStream

from aican.configuration.reload import Configuration, Loaded, read_settings
from aican.configuration.settings import Settings
from aican.entrypoints.hangup import ending_on_termination, reload_on

MUMBLE: Final = """
[assistant.acp]
command = "agent"

[transport]
adapter = "mumble"

[transport.mumble]
host = "voice.example.org"
password = "secret"
server_certificate = "/etc/aican/server.pem"
"""
SETTLE: Final = "[end_of_turn]\nsettle = 2.0\n"
LONGER_SETTLE: Final = "[end_of_turn]\nsettle = 3.0\n"
OTHER_LOG: Final = 'log_file = "/var/log/other.log"\n'
NO_ENVIRONMENT: dict[str, str] = {}


def written(path: Path, text: str) -> Path:
    _ = path.write_text(text + MUMBLE, encoding="utf-8")
    return path


def running_from(path: Path) -> Loaded:
    loaded = read_settings(written(path, ""))
    assert isinstance(loaded, Loaded)
    return loaded


async def hangups_after_writing(path: Path, *texts: str) -> AsyncIterator[None]:
    for text in texts:
        _ = written(path, text)
        yield None


type Retune = Callable[[Settings], Awaitable[Settings]]


def taking_all(sent: MemoryObjectSendStream[Settings]) -> Retune:
    async def take(settings: Settings) -> Settings:
        await sent.send(settings)
        return settings

    return take


def refusing_all(running: Settings, sent: MemoryObjectSendStream[Settings]) -> Retune:
    async def refuse(settings: Settings) -> Settings:
        await sent.send(settings)
        return running

    return refuse


class Published(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


async def reloading(
    path: Path,
    texts: tuple[str, ...],
    environ: dict[str, str],
    retune: Callable[[Settings, MemoryObjectSendStream[Settings]], Retune],
    published: Published,
) -> tuple[list[Settings], Configuration]:
    sent, received = anyio.create_memory_object_stream[Settings](math.inf)
    configuration = Configuration(path=path, loaded=running_from(path))
    retuning = retune(configuration.loaded.settings, sent)
    async with received:
        async with sent:
            await reload_on(hangups_after_writing(path, *texts), configuration, environ, retuning, published)
        return [settings async for settings in received], configuration


async def handed_over(
    path: Path,
    texts: tuple[str, ...],
    environ: dict[str, str],
    retune: Callable[[Settings, MemoryObjectSendStream[Settings]], Retune],
) -> list[Settings]:
    return (await reloading(path, texts, environ, retune, Published()))[0]


async def published_after(path: Path, *texts: str) -> Published:
    published = Published()
    _ = await reloading(path, texts, NO_ENVIRONMENT, lambda _running, sent: taking_all(sent), published)
    return published


async def configured_after_refusing(path: Path, *texts: str) -> Configuration:
    return (await reloading(path, texts, NO_ENVIRONMENT, refusing_all, Published()))[1]


async def retuned_after(path: Path, *texts: str, environ: dict[str, str]) -> list[Settings]:
    return await handed_over(path, texts, environ, lambda _running, sent: taking_all(sent))


async def refused_after(path: Path, *texts: str) -> list[Settings]:
    return await handed_over(path, texts, NO_ENVIRONMENT, refusing_all)


async def first_retuned(path: Path, *texts: str) -> Settings:
    return (await retuned_after(path, *texts, environ=NO_ENVIRONMENT))[0]


async def retunings(path: Path, *texts: str) -> int:
    return len(await retuned_after(path, *texts, environ=NO_ENVIRONMENT))


@pytest.fixture
def logs(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    caplog.set_level(logging.INFO)
    return caplog


@pytest.mark.anyio
async def test_a_hangup_hands_the_reloaded_settings_over(tmp_path: Path) -> None:
    assert (await first_retuned(tmp_path / "config.toml", SETTLE)).end_of_turn.settle == 2.0


@pytest.mark.anyio
async def test_a_reload_that_applies_nothing_hands_nothing_over(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", OTHER_LOG) == 0


@pytest.mark.anyio
async def test_an_invalid_file_hands_nothing_over(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", "[end_of_turn\n") == 0


@pytest.mark.anyio
async def test_the_next_reload_compares_with_the_settings_now_running(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", SETTLE, SETTLE) == 1


@pytest.mark.anyio
async def test_a_reload_after_an_invalid_file_still_applies_its_settings(tmp_path: Path) -> None:
    assert (await first_retuned(tmp_path / "config.toml", "[end_of_turn\n", SETTLE)).end_of_turn.settle == 2.0


@pytest.mark.anyio
async def test_each_reload_that_applies_a_change_hands_it_over(tmp_path: Path) -> None:
    assert await retunings(tmp_path / "config.toml", SETTLE, LONGER_SETTLE) == 2


async def logged_after(path: Path, *texts: str, environ: dict[str, str]) -> None:
    _ = await retuned_after(path, *texts, environ=environ)


@pytest.mark.anyio
async def test_the_settings_applied_are_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", SETTLE, environ=NO_ENVIRONMENT)
    assert "settings reloaded: applied end_of_turn.settle" in logs.text


@pytest.mark.anyio
async def test_the_settings_that_need_a_restart_are_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", OTHER_LOG, environ=NO_ENVIRONMENT)
    assert "settings reloaded: a restart is needed for log_file" in logs.text


@pytest.mark.anyio
async def test_a_setting_the_environment_holds_is_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", SETTLE, environ={"AICAN_END_OF_TURN__SETTLE": "1.0"})
    assert (
        "settings reloaded: end_of_turn.settle is set by AICAN_END_OF_TURN__SETTLE, "
        "which wins over the file and keeps it until a restart"
    ) in logs.text


@pytest.mark.anyio
async def test_a_reload_that_changes_nothing_says_so(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", "", environ=NO_ENVIRONMENT)
    assert "settings reloaded: nothing changed" in logs.text


@pytest.mark.anyio
async def test_an_invalid_file_is_logged_with_its_reason(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    await logged_after(tmp_path / "config.toml", "[end_of_turn\n", environ=NO_ENVIRONMENT)
    assert "settings not reloaded, the running ones are kept: " in logs.text


@pytest.mark.anyio
async def test_a_setting_refused_while_applied_is_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    _ = await refused_after(tmp_path / "config.toml", SETTLE)
    assert "settings reloaded: end_of_turn.settle refused, the running values are kept" in logs.text


@pytest.mark.anyio
async def test_a_setting_refused_while_applied_is_not_logged_as_applied(
    tmp_path: Path, logs: pytest.LogCaptureFixture
) -> None:
    _ = await refused_after(tmp_path / "config.toml", SETTLE)
    assert "settings reloaded: applied" not in logs.text


@pytest.mark.anyio
async def test_a_setting_refused_while_applied_is_tried_again_at_the_next_reload(tmp_path: Path) -> None:
    assert len(await refused_after(tmp_path / "config.toml", SETTLE, SETTLE)) == 2


@pytest.mark.anyio
async def test_a_reload_that_applies_a_change_publishes_the_keys_it_changed(tmp_path: Path) -> None:
    assert await published_after(tmp_path / "config.toml", SETTLE) == [
        Reloaded(changed=frozenset({"end_of_turn.settle"}))
    ]


@pytest.mark.anyio
async def test_a_reload_that_applies_nothing_publishes_nothing(tmp_path: Path) -> None:
    assert await published_after(tmp_path / "config.toml", OTHER_LOG) == []


@pytest.mark.anyio
async def test_the_configuration_read_holds_the_settings_taken(tmp_path: Path) -> None:
    configuration = await configured_after_refusing(tmp_path / "config.toml", SETTLE)
    assert configuration.loaded.settings.end_of_turn.settle != 2.0


@pytest.mark.anyio
async def test_a_termination_ends_what_is_served_and_lets_it_close() -> None:
    closed: list[str] = []

    with anyio.fail_after(5.0):
        async with ending_on_termination():
            try:
                os.kill(os.getpid(), signal.SIGTERM)
                await anyio.sleep_forever()
            finally:
                with anyio.CancelScope(shield=True):
                    await anyio.lowlevel.checkpoint()
                    closed.append("closed")

    assert closed == ["closed"]


@pytest.mark.anyio
async def test_a_second_termination_does_not_cut_the_closing_short() -> None:
    closed: list[str] = []

    with anyio.fail_after(5.0):
        async with ending_on_termination():
            try:
                os.kill(os.getpid(), signal.SIGTERM)
                await anyio.sleep_forever()
            finally:
                os.kill(os.getpid(), signal.SIGTERM)
                closed.append("closed")

    assert closed == ["closed"]


@pytest.mark.anyio
async def test_what_ends_by_itself_leaves_nothing_waiting() -> None:
    with anyio.fail_after(5.0):
        async with ending_on_termination():
            await anyio.lowlevel.checkpoint()


BRIDGE_SERVING_OVER_HTTP: Final = """
import http.client, logging
from urllib.parse import urlsplit
import anyio
from aican.entrypoints.hangup import ending_on_termination
from aican_assistant_acp.implementation.acp.loopback import served_over_http
from aican_assistant_acp.implementation.acp.voice import Voice, voice_server
from aican_testing.assistant_conformance import Session, bridge_of

async def ignored(_chunk):
    await anyio.lowlevel.checkpoint()

def reached(url):
    split = urlsplit(url)
    connection = http.client.HTTPConnection(split.hostname, split.port, timeout=10)
    connection.request("GET", split.path)
    connection.getresponse().read()
    connection.close()

async def main():
    server = voice_server(Voice(bridge=bridge_of(Session()), spoke=ignored, meta={}), "voice")
    async with ending_on_termination(), served_over_http(server) as endpoint:
        await anyio.to_thread.run_sync(reached, endpoint.url)
        print("serving", flush=True)
        await anyio.sleep_forever()

logging.basicConfig(level=logging.INFO, format="%(message)s")
anyio.run(main)
"""
ENDED: Final = "termination asked: the bridge ends"
UNSERVED: Final = "the bridge's own tools are no longer served over HTTP"


async def terminated_while_serving_over_http() -> tuple[int | None, list[str]]:
    async with await anyio.open_process([sys.executable, "-c", BRIDGE_SERVING_OVER_HTTP]) as process:
        assert process.stdout is not None
        assert process.stderr is not None
        _ = await process.stdout.receive()
        process.send_signal(signal.SIGTERM)
        logged = b"".join([chunk async for chunk in process.stderr]).decode()
        status = await process.wait()
    return status, [line for line in logged.splitlines() if line in {ENDED, UNSERVED}]


@pytest.mark.anyio
async def test_a_termination_while_the_tools_are_served_over_http_ends_the_bridge_after_the_server() -> None:
    with anyio.fail_after(30.0):
        terminated = await terminated_while_serving_over_http()
    assert terminated == (0, [ENDED, UNSERVED])
