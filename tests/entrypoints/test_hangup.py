import logging
import math
import os
import signal
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_kernel.events import Event, Reloaded
from aican_local_control.choices import AlreadyOn, Disallowed, KeptOn, SwitchedTo, TransportChoice
from anyio.streams.memory import MemoryObjectSendStream

from aican.configuration.reload import Configuration, Loaded, read_settings
from aican.configuration.settings import Settings
from aican.entrypoints.hangup import Choice, Effects, chooser, ending_on_termination, forwarded, reload_on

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
    def __init__(self) -> None:
        super().__init__()
        self.restarts: list[tuple[str, ...]] = []

    async def __call__(self, event: Event, /) -> None:
        self.append(event)

    def restarting(self, keys: tuple[str, ...]) -> None:
        self.restarts.append(keys)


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
            effects = Effects(retune=retuning, publish=published, restarting=published.restarting)
            await reload_on(hangups_after_writing(path, *texts), configuration, environ, effects)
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


LOOPBACK: Final = MUMBLE.replace('adapter = "mumble"', 'adapter = "loopback"\nallowed = ["loopback", "mumble"]')


async def unchanged(settings: Settings) -> Settings:
    return settings


def written_whole(path: Path, text: str) -> Path:
    _ = path.write_text(text, encoding="utf-8")
    return path


async def hangup_after_writing_whole(path: Path, text: str) -> AsyncIterator[None]:
    _ = written_whole(path, text)
    yield None


async def logged_after_writing_whole(path: Path, text: str) -> None:
    configuration = Configuration(path=path, loaded=running_from(path))
    published = Published()
    effects = Effects(retune=unchanged, publish=published, restarting=published.restarting)
    await reload_on(hangup_after_writing_whole(path, text), configuration, NO_ENVIRONMENT, effects)


@pytest.mark.anyio
async def test_a_transport_the_bridge_was_not_launched_for_is_refused_with_its_reason(
    tmp_path: Path, logs: pytest.LogCaptureFixture
) -> None:
    await logged_after_writing_whole(tmp_path / "config.toml", LOOPBACK + "[transport.loopback]\n")
    assert (
        "settings reloaded: the transport loopback is refused, the running one is kept: the bridge was launched "
        "for mumble only, and launches those of transport.allowed at its next start or sleep"
    ) in logs.text


@pytest.mark.anyio
async def test_a_reload_that_applies_a_change_publishes_the_keys_it_changed(tmp_path: Path) -> None:
    assert await published_after(tmp_path / "config.toml", SETTLE) == [
        Reloaded(changed=frozenset({"end_of_turn.settle"}))
    ]


@pytest.mark.anyio
async def test_a_reload_that_applies_nothing_publishes_nothing(tmp_path: Path) -> None:
    assert await published_after(tmp_path / "config.toml", OTHER_LOG) == []


@pytest.mark.anyio
async def test_the_settings_that_need_a_restart_are_handed_over(tmp_path: Path) -> None:
    assert (await published_after(tmp_path / "config.toml", OTHER_LOG)).restarts == [("log_file",)]


@pytest.mark.anyio
async def test_a_reload_that_needs_no_restart_hands_nothing_over_for_it(tmp_path: Path) -> None:
    assert (await published_after(tmp_path / "config.toml", SETTLE)).restarts == []


@pytest.mark.anyio
async def test_the_configuration_read_holds_the_settings_taken(tmp_path: Path) -> None:
    configuration = await configured_after_refusing(tmp_path / "config.toml", SETTLE)
    assert configuration.loaded.settings.end_of_turn.settle != 2.0


CHOOSABLE: Final = (
    MUMBLE.replace('adapter = "mumble"', 'adapter = "mumble"\nallowed = ["loopback", "mumble"]')
    + "[transport.loopback]\n"
)
WAITED: Final = "the transport loopback could not open: the bridge keeps mumble, and its log says why"


class Answers(list[TransportChoice]):
    async def __call__(self, choice: TransportChoice, /) -> None:
        self.append(choice)


async def requests_of(path: Path, answers: Answers, *requests: str) -> AsyncIterator[object]:
    for request in requests:
        if request.startswith("choose "):
            yield Choice(transport=request.removeprefix("choose "), answer=answers)
        else:
            _ = written_whole(path, CHOOSABLE + request)
            yield None


@dataclass(frozen=True, slots=True, kw_only=True)
class Requested:
    answers: Answers
    retuned: list[Settings]
    published: Published
    configuration: Configuration


async def requested(
    path: Path, retune: Callable[[Settings, MemoryObjectSendStream[Settings]], Retune], *requests: str
) -> Requested:
    configuration = Configuration(path=path, loaded=running_from_whole(path))
    sent, received = anyio.create_memory_object_stream[Settings](math.inf)
    answers, published = Answers(), Published()
    effects = Effects(
        retune=retune(configuration.loaded.settings, sent), publish=published, restarting=published.restarting
    )
    async with received:
        async with sent:
            await reload_on(requests_of(path, answers, *requests), configuration, NO_ENVIRONMENT, effects)
        retuned = [settings async for settings in received]
    return Requested(answers=answers, retuned=retuned, published=published, configuration=configuration)


def running_from_whole(path: Path) -> Loaded:
    loaded = read_settings(written_whole(path, CHOOSABLE))
    assert isinstance(loaded, Loaded)
    return loaded


async def taken_after(path: Path, *requests: str) -> Requested:
    return await requested(path, lambda _running, sent: taking_all(sent), *requests)


async def refused_after_requests(path: Path, *requests: str) -> Requested:
    return await requested(path, refusing_all, *requests)


@pytest.mark.anyio
async def test_a_transport_the_bridge_was_not_launched_for_is_disallowed(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose pipewire")).answers == [
        Disallowed(reason="the transport pipewire is refused: the running bridge allows only loopback, mumble")
    ]


@pytest.mark.anyio
async def test_the_transport_the_bridge_runs_on_is_already_on(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose mumble")).answers == [AlreadyOn(transport="mumble")]


@pytest.mark.anyio
async def test_a_transport_chosen_that_opens_is_switched_to(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose loopback")).answers == [
        SwitchedTo(transport="loopback")
    ]


@pytest.mark.anyio
async def test_a_transport_chosen_is_handed_over(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose loopback")).retuned[0].transport.adapter == "loopback"


@pytest.mark.anyio
async def test_a_transport_chosen_that_does_not_open_keeps_the_running_one(tmp_path: Path) -> None:
    assert (await refused_after_requests(tmp_path / "config.toml", "choose loopback")).answers == [
        KeptOn(reason=WAITED)
    ]


@pytest.mark.anyio
async def test_a_transport_chosen_that_does_not_open_asks_for_no_restart(tmp_path: Path) -> None:
    assert (await refused_after_requests(tmp_path / "config.toml", "choose loopback")).published.restarts == []


@pytest.mark.anyio
async def test_a_transport_chosen_that_does_not_open_is_not_remembered(tmp_path: Path) -> None:
    assert (await refused_after_requests(tmp_path / "config.toml", "choose loopback")).configuration.chosen is None


@pytest.mark.anyio
async def test_a_transport_chosen_is_remembered(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose loopback")).configuration.chosen == "loopback"


@pytest.mark.anyio
async def test_the_transport_already_on_is_remembered_once_chosen(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose mumble")).configuration.chosen == "mumble"


@pytest.mark.anyio
async def test_a_transport_disallowed_is_not_remembered(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose pipewire")).configuration.chosen is None


@pytest.mark.anyio
async def test_a_transport_chosen_does_not_read_the_file_again(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    configuration = Configuration(path=path, loaded=running_from_whole(path))
    _ = written_whole(path, CHOOSABLE + SETTLE)
    published = Published()
    sent, received = anyio.create_memory_object_stream[Settings](math.inf)
    effects = Effects(retune=taking_all(sent), publish=published, restarting=published.restarting)
    async with received:
        async with sent:
            await reload_on(requests_of(path, Answers(), "choose loopback"), configuration, NO_ENVIRONMENT, effects)
        assert (await received.receive()).end_of_turn.settle != 2.0


@pytest.mark.anyio
async def test_a_transport_chosen_publishes_the_keys_it_changed(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose loopback")).published == [
        Reloaded(changed=frozenset({"transport.adapter"}))
    ]


@pytest.mark.anyio
async def test_a_transport_chosen_wins_over_the_file_at_the_next_reload(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose loopback", SETTLE)).retuned[1].transport.adapter == (
        "loopback"
    )


@pytest.mark.anyio
async def test_a_reload_after_a_choice_still_applies_the_file(tmp_path: Path) -> None:
    assert (await taken_after(tmp_path / "config.toml", "choose loopback", SETTLE)).retuned[1].end_of_turn.settle == 2.0


@pytest.mark.anyio
async def test_a_reload_after_a_choice_does_not_switch_back(tmp_path: Path) -> None:
    assert len((await taken_after(tmp_path / "config.toml", "choose loopback", "")).retuned) == 1


@pytest.mark.anyio
async def test_a_transport_chosen_is_logged(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    _ = await taken_after(tmp_path / "config.toml", "choose loopback")
    assert "the transport loopback is chosen for this session" in logs.text


@pytest.mark.anyio
async def test_the_transport_already_on_is_logged_once_chosen(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    _ = await taken_after(tmp_path / "config.toml", "choose mumble")
    assert "the transport mumble is chosen for this session" in logs.text


@pytest.mark.anyio
async def test_a_transport_chosen_is_not_logged_as_a_reload(tmp_path: Path, logs: pytest.LogCaptureFixture) -> None:
    _ = await taken_after(tmp_path / "config.toml", "choose loopback")
    assert "settings reloaded" not in logs.text


async def chosen_through_the_reload(path: Path, name: str) -> list[TransportChoice]:
    configuration = Configuration(path=path, loaded=running_from_whole(path))
    published = Published()
    effects = Effects(retune=unchanged, publish=published, restarting=published.restarting)
    requests_in, requests_out = anyio.create_memory_object_stream[object](math.inf)
    chosen: list[TransportChoice] = []
    async with requests_out, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(reload_on, requests_out, configuration, NO_ENVIRONMENT, effects)
        async with requests_in:
            chosen.append(await chooser(requests_in)(name))
    return chosen


@pytest.mark.anyio
async def test_a_choice_reaches_the_reload_and_brings_its_answer_back(tmp_path: Path) -> None:
    assert await chosen_through_the_reload(tmp_path / "config.toml", "mumble") == [AlreadyOn(transport="mumble")]


async def asked(choose: Callable[[str], Awaitable[TransportChoice]], name: str) -> None:
    _ = await choose(name)


async def left_by_its_caller(name: str) -> object:
    requests_in, requests_out = anyio.create_memory_object_stream[object](math.inf)
    async with requests_in, requests_out, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(asked, chooser(requests_in), name)
        request = await requests_out.receive()
        tasks.cancel_scope.cancel()
        return request


async def one_request(request: object) -> AsyncIterator[object]:
    yield request


@pytest.mark.anyio
async def test_a_choice_whose_caller_has_left_is_still_taken(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    configuration = Configuration(path=path, loaded=running_from_whole(path))
    published = Published()
    effects = Effects(retune=unchanged, publish=published, restarting=published.restarting)
    await reload_on(one_request(await left_by_its_caller("mumble")), configuration, NO_ENVIRONMENT, effects)
    assert configuration.chosen == "mumble"


async def two_hangups() -> AsyncIterator[object]:
    yield signal.SIGHUP
    yield signal.SIGHUP


@pytest.mark.anyio
async def test_each_hangup_is_forwarded_as_a_reload_request() -> None:
    requests_in, requests_out = anyio.create_memory_object_stream[object](math.inf)
    async with requests_out:
        async with requests_in:
            await forwarded(two_hangups(), requests_in)
        assert [request async for request in requests_out] == [signal.SIGHUP, signal.SIGHUP]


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
