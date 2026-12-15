import json
import logging
import logging.config
import os
import sysconfig
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, Never

import anyio
import anyio.lowlevel
import pytest
from aican_kernel.bus import Bus
from aican_kernel.events import Failed, Ready
from aican_kernel.problems import Category, Problem
from aican_testing.acp_agent import launch
from anyio.abc import TaskStatus

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.reload import Configuration, Loaded
from aican.configuration.sections import validated
from aican.configuration.settings import Settings, default_config_file, history_directory
from aican.entrypoints.bridge import ASLEEP_AMONG, Asleep, Reloading, config_file, main, now, relogged, serve, watched
from aican.entrypoints.commands.running_bridge import pid_file
from aican.entrypoints.commands.session import START, STOP
from aican.entrypoints.conversation.updates import AssistantSide
from aican.entrypoints.speaking.speech import SPEECH_SYNTHESIS
from aican.entrypoints.voice import Conversing, Wiring
from aican.features.conversation.abilities.hold_conversation.domain.assistant import (
    AgentMessageChunk,
    Prompt,
    SessionUpdate,
)
from aican.features.conversation.domain.turn_taking import AssistantBusy, AssistantIdle
from aican.libraries.pid_file.pid_file import written

if TYPE_CHECKING:
    from aican_kernel.launches import Environment

PATIENCE: Final = 30.0
GOODBYE: Final = "See you."
BYE: Final = Prompt(text="Bye.", interrupted=True, notes=())
GOODBYE_TOLD: Final = AgentMessageChunk(text=GOODBYE, recording=None, closing=True)
SAYING_GOODBYE: Final[dict[str, object]] = {"turn": [{"play": {"path": "song.ogg", "label": ""}}, {"goodbye": GOODBYE}]}
CRASHING: Final[dict[str, object]] = {"turn": [{"crash": 3}]}

RELOADING: Final[dict[str, object]] = {"loads": True, "resumes": True}

type Talk = Callable[[FakeConversation, AssistantSide], Coroutine[object, object, None]]


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for variable in ("XDG_RUNTIME_DIR", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(variable, str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def plain_logging() -> Iterator[None]:
    yield
    logging.captureWarnings(capture=False)
    for handler in logging.getLogger().handlers[:]:
        logging.getLogger().removeHandler(handler)
        handler.close()
    logging.config.dictConfig({"version": 1, "disable_existing_loggers": False})


def file_of(home: Path, script: dict[str, object]) -> dict[str, object]:
    command, args = launch(script)
    return {
        "language": "en",
        "log_file": str(home / "aican.log"),
        "transport": {"adapter": "loopback", "loopback": {"visits": [0.0]}},
        "clips": {"source": {"adapter": "none"}},
        "command_sheets": {"directory": str(home / "sheets")},
        "assistant": {"acp": {"command": command, "args": list(args), "session_file": str(home / "session")}},
    }


def settings_of(file: dict[str, object]) -> Settings:
    settings = validated(file)
    assert isinstance(settings, Settings)
    return settings


def configuration_of(home: Path, script: dict[str, object]) -> Configuration:
    file = file_of(home, script)
    return Configuration(path=home / "config.toml", loaded=Loaded(settings=settings_of(file), file=file))


def keeping_history(home: Path) -> Configuration:
    file = {**file_of(home, SAYING_GOODBYE), "agent_output": {"history": True}}
    return Configuration(path=home / "config.toml", loaded=Loaded(settings=settings_of(file), file=file))


class Orders:
    def __init__(self) -> None:
        self._pending: list[int] = []
        self._given: anyio.Event = anyio.Event()

    def give(self, order: int) -> None:
        self._pending.append(order)
        self._given.set()

    async def __aiter__(self) -> AsyncIterator[int]:
        while True:
            await self._given.wait()
            self._given = anyio.Event()
            orders, self._pending = self._pending, []
            for order in orders:
                yield order


def fake(talk: Talk, *, calls: int = 0) -> FakeConversation:
    return FakeConversation(talk=talk, calls=calls)


@dataclass(slots=True, kw_only=True)
class FakeConversation:
    talk: Talk
    calls: int
    started: int = 0
    failures: int = 0
    retuned: list[Settings] = field(default_factory=list[Settings])
    told: list[SessionUpdate] = field(default_factory=list[SessionUpdate])
    reloaded: anyio.Event = field(default_factory=anyio.Event)
    over: anyio.Event = field(default_factory=anyio.Event)
    loading: Callable[[], Awaitable[None]] = anyio.lowlevel.checkpoint
    sessions: Orders = field(default_factory=Orders)
    bus: Bus = field(default_factory=lambda: Bus(buffer=1))

    async def __call__(
        self,
        _settings: Settings,
        _language: LanguagePack,
        side: AssistantSide,
        wiring: Wiring,
        /,
        *,
        task_status: TaskStatus[Conversing],
    ) -> None:
        self.bus = wiring.bus
        await wiring.bus.publish(Ready(brick=SPEECH_SYNTHESIS))
        async with anyio.create_task_group() as tasks:

            async def started() -> None:
                self.started += 1
                _ = tasks.start_soon(self.talk, self, side)

            async def ended() -> None:
                if self.started > self.calls:
                    self.over.set()
                self.sessions.give(START)

            async def failed() -> None:
                self.failures += 1
                if self.failures > self.calls:
                    self.over.set()

            async def leave() -> None:
                self.over.set()

            side.worked(AssistantBusy(at=0.0))
            await self.loading()
            task_status.started(
                Conversing(retune=self.retune, started=started, ended=ended, failed=failed, leave=leave)
            )
            await anyio.sleep_forever()

    async def retune(self, settings: Settings) -> Settings:
        self.retuned.append(settings)
        self.reloaded.set()
        return settings

    async def until_the_goodbye(self, side: AssistantSide) -> None:
        async for update in side.updates:
            self.told.append(update)
            if update == GOODBYE_TOLD:
                return


async def saying_goodbye(conversation: FakeConversation, side: AssistantSide) -> None:
    await side.assistant.prompt(BYE)
    await conversation.until_the_goodbye(side)
    await side.assistant.close()


async def telling_then_leaving(conversation: FakeConversation, side: AssistantSide) -> None:
    await side.assistant.tell("News.")
    await conversation.until_the_goodbye(side)
    await side.assistant.cancel()
    await side.assistant.close()


async def losing_the_voice(conversation: FakeConversation, side: AssistantSide) -> None:
    lost = Problem(category=Category.RECOVERING, message="lost", detail="")
    await conversation.bus.publish(Failed(brick=SPEECH_SYNTHESIS, problem=lost))
    await anyio.wait_all_tasks_blocked()
    await conversation.bus.publish(Ready(brick=SPEECH_SYNTHESIS))
    await conversation.until_the_goodbye(side)
    await side.assistant.close()


async def reloading_then_leaving(conversation: FakeConversation, side: AssistantSide) -> None:
    await conversation.reloaded.wait()
    await side.assistant.close()


async def asking(_conversation: FakeConversation, side: AssistantSide) -> None:
    await side.assistant.prompt(BYE)


async def hung_up(path: Path, text: str | None) -> AsyncIterator[None]:
    if text is not None:
        _ = await anyio.Path(path).write_text(text, encoding="utf-8")
        yield
    await anyio.sleep_forever()


def ignored(_after: float) -> None:
    return None


async def served(
    configuration: Configuration, talk: Talk, *, calls: int = 0, text: str | None = None
) -> FakeConversation:
    conversation = fake(talk, calls=calls)
    hangups = hung_up(configuration.path, text)
    reloading = Reloading(configuration=configuration, hangups=hangups, sessions=conversation.sessions, rewatch=ignored)
    with anyio.fail_after(PATIENCE):
        async with anyio.create_task_group() as tasks:
            settings = configuration.loaded.settings
            _ = tasks.start_soon(serve, conversation, settings, language_pack("en"), reloading, frozenset[str]())
            await conversation.over.wait()
            tasks.cancel_scope.cancel()
    return conversation


def notices(conversation: FakeConversation) -> list[str]:
    notice = language_pack("en").new_session
    return [each.text for each in conversation.told if isinstance(each, AgentMessageChunk) and each.text == notice]


@pytest.mark.anyio
async def test_each_call_after_a_goodbye_opens_a_conversation(home: Path) -> None:
    assert (await served(configuration_of(home, SAYING_GOODBYE), saying_goodbye, calls=2)).started == 3


@pytest.mark.anyio
async def test_calls_one_after_a_goodbye_open_new_sessions_without_a_notice(home: Path) -> None:
    conversation = await served(configuration_of(home, {**SAYING_GOODBYE, **RELOADING}), saying_goodbye, calls=1)
    assert notices(conversation) == []


async def hearing_the_notice(conversation: FakeConversation, side: AssistantSide) -> None:
    conversation.told.append(await anext(side.updates))
    await side.assistant.close()


@pytest.mark.anyio
async def test_a_session_the_agent_lost_is_told_once_the_voice_is_ready(home: Path) -> None:
    _ = (home / "session").write_text("lost", encoding="utf-8")
    conversation = await served(configuration_of(home, SAYING_GOODBYE), hearing_the_notice)
    assert len(notices(conversation)) == 1


@pytest.mark.anyio
async def test_the_assistant_is_told_the_news(home: Path) -> None:
    conversation = await served(configuration_of(home, SAYING_GOODBYE), telling_then_leaving)
    assert GOODBYE_TOLD in conversation.told


@pytest.mark.anyio
async def test_the_assistant_is_told_that_a_lost_voice_is_back(home: Path) -> None:
    conversation = await served(configuration_of(home, SAYING_GOODBYE), losing_the_voice)
    assert GOODBYE_TOLD in conversation.told


TOML: Final = """
language = "en"
log_file = "{home}/aican.log"
hang_after = 7.0
[transport]
adapter = "loopback"
[transport.loopback]
visits = [0.0]
[clips.source]
adapter = "none"
[command_sheets]
directory = "{home}/sheets"
[assistant.acp]
command = "{command}"
args = {args}
session_file = "{home}/session"
"""


def toml_of(home: Path, command: str, args: tuple[str, ...]) -> str:
    return TOML.format(home=home, command=command, args=json.dumps(list(args)))


@pytest.mark.anyio
async def test_the_conversation_is_kept_in_the_history(home: Path) -> None:
    _ = await served(keeping_history(home), telling_then_leaving)
    assert [path.name async for path in anyio.Path(history_directory()).iterdir()] == ["scripted.jsonl"]


@pytest.mark.anyio
async def test_the_settings_reloaded_are_handed_to_the_conversation(home: Path) -> None:
    configuration = configuration_of(home, SAYING_GOODBYE)
    conversation = await served(configuration, reloading_then_leaving, text=toml_of(home, *launch(SAYING_GOODBYE)))
    assert [settings.hang_after for settings in conversation.retuned] == [7.0]


async def ended_by_its_agent(home: Path) -> FakeConversation:
    conversation = fake(asking)
    with anyio.fail_after(PATIENCE):
        _ = await watched(conversation, configuration_of(home, CRASHING), frozenset())
    return conversation


@pytest.mark.anyio
async def test_the_bridge_ends_with_an_agent_that_stops_by_itself(home: Path) -> None:
    assert (await ended_by_its_agent(home)).started == 1


@pytest.mark.anyio
async def test_the_bridge_writes_its_process_where_a_reload_finds_it(
    home: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    _ = await ended_by_its_agent(home)
    assert f"process {os.getpid()} written to {pid_file()}" in caplog.text


@pytest.mark.anyio
async def test_a_second_bridge_says_that_a_reload_reaches_the_first(
    home: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with written(pid_file()):
        _ = await ended_by_its_agent(home)
    assert f"{pid_file()} is held by another bridge" in caplog.text


def unlaunchable(home: Path) -> Configuration:
    file = {**file_of(home, {}), "assistant": {"acp": {"command": str(home / "no-agent")}}}
    return Configuration(path=home / "config.toml", loaded=Loaded(settings=settings_of(file), file=file))


@pytest.mark.anyio
async def test_a_bridge_whose_agent_cannot_be_launched_says_so(home: Path) -> None:
    assert (await served(unlaunchable(home), asking)).failures == 1


@pytest.mark.anyio
async def test_a_bridge_whose_agent_cannot_be_launched_launches_it_again_on_a_new_call(home: Path) -> None:
    assert (await served(unlaunchable(home), asking, calls=1)).failures == 2


def logging_to(home: Path, name: str, level: str = "INFO") -> Settings:
    handlers = {"file": {"class": "logging.FileHandler", "filename": str(home / name)}}
    section = {"handlers": handlers, "root": {"level": level, "handlers": ["file"]}}
    return settings_of({**file_of(home, {}), "logging": section})


def test_a_logging_left_alone_is_not_applied_again(home: Path) -> None:
    settings = logging_to(home, "first.log")
    assert relogged(settings, settings) is settings


def test_a_logging_changed_is_applied(home: Path) -> None:
    _ = relogged(logging_to(home, "first.log"), logging_to(home, "second.log"))
    assert (home / "second.log").exists()


def test_a_logging_that_cannot_be_applied_is_kept(home: Path) -> None:
    running = logging_to(home, "first.log")
    assert relogged(running, logging_to(home, "second.log", "LOUD")).logging == running.logging


def started_with(home: Path, text: str) -> None:
    config = home / "config.toml"
    _ = config.write_text(text, encoding="utf-8")
    main(["--config", str(config)], talk=fake(asking))


def test_the_bridge_runs_on_the_settings_file_given(home: Path) -> None:
    started_with(home, toml_of(home, *launch(CRASHING)))
    assert "the bridge wakes up" in (home / "aican.log").read_text(encoding="utf-8")


def test_the_bridge_does_not_start_on_refused_settings(home: Path) -> None:
    with pytest.raises(SystemExit, match="nothing started"):
        started_with(home, "[transport]\nadapter = 'loopback'\nspeed = 2\n")


def test_the_time_of_the_board_carries_its_time_zone() -> None:
    assert now().utcoffset() is not None


def test_the_config_file_is_in_the_user_configuration_directory_by_default() -> None:
    assert config_file([]) == default_config_file()


def test_the_config_file_can_be_given_on_the_command_line() -> None:
    assert config_file(["--config", "/etc/aican.toml"]) == Path("/etc/aican.toml")


def sleepy(home: Path, *visits: float) -> Configuration:
    file = {
        **file_of(home, SAYING_GOODBYE),
        "transport": {"adapter": "loopback", "loopback": {"visits": list(visits)}},
        "standby": {"after": 0.05},
    }
    return Configuration(path=home / "config.toml", loaded=Loaded(settings=settings_of(file), file=file))


async def lived(conversation: FakeConversation, configuration: Configuration, *orders: int) -> Asleep | None:
    for order in orders:
        conversation.sessions.give(order)
    reloading = Reloading(
        configuration=configuration,
        hangups=hung_up(configuration.path, None),
        sessions=conversation.sessions,
        rewatch=ignored,
    )
    with anyio.fail_after(PATIENCE):
        return await serve(conversation, configuration.loaded.settings, language_pack("en"), reloading, frozenset())


async def silent(_conversation: FakeConversation, side: AssistantSide) -> None:
    side.worked(AssistantIdle())


@pytest.mark.anyio
async def test_the_bridge_goes_back_to_sleep_once_the_speaker_left_for_the_grace_delay(home: Path) -> None:
    assert await lived(fake(silent), sleepy(home, 0.0, 0.01))


@pytest.mark.anyio
async def test_the_session_of_an_agent_left_without_a_goodbye_is_kept_for_the_next_wake(home: Path) -> None:
    _ = await lived(fake(silent), sleepy(home, 0.0, 0.01))
    assert (home / "session").exists()


@pytest.mark.anyio
async def test_a_goodbye_puts_to_sleep_a_bridge_whose_transport_tells_no_presence(home: Path) -> None:
    assert await lived(fake(saying_goodbye), sleepy(home), START)


async def confirming_the_end(conversation: FakeConversation, side: AssistantSide) -> None:
    await side.assistant.prompt(BYE)
    await conversation.until_the_goodbye(side)
    await side.assistant.end()


@pytest.mark.anyio
async def test_a_confirmed_end_puts_to_sleep_a_bridge_the_speaker_has_not_left(home: Path) -> None:
    assert await lived(fake(confirming_the_end), sleepy(home, 0.0))


async def agent_up(home: Path) -> None:
    if not await anyio.Path(home / "session").exists():
        await anyio.sleep(0.01)
        await agent_up(home)


@pytest.mark.anyio
async def test_the_bridge_sleeps_at_once_when_asked_to_end_a_session_that_still_loads(home: Path) -> None:
    conversation = fake(silent)

    async def stopped_while_loading() -> None:
        await agent_up(home)
        conversation.sessions.give(STOP)
        await anyio.sleep_forever()

    conversation.loading = stopped_while_loading
    assert await lived(conversation, sleepy(home), START)


@pytest.mark.anyio
async def test_an_asked_end_of_session_is_handed_to_the_conversation(home: Path) -> None:
    conversation = fake(silent)

    async def stopping(_conversation: FakeConversation, _side: AssistantSide) -> None:
        conversation.sessions.give(STOP)

    conversation.talk = stopping
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(lived, conversation, configuration_of(home, SAYING_GOODBYE))
        with anyio.fail_after(PATIENCE):
            await conversation.over.wait()
        tasks.cancel_scope.cancel()
    assert conversation.started == 1


@pytest.mark.anyio
async def test_nothing_is_loaded_until_a_communication_starts(home: Path) -> None:
    conversation = fake(silent)
    with anyio.move_on_after(0.3):
        _ = await lived(conversation, sleepy(home, 60.0))
    assert conversation.started == 0


async def slept_among(home: Path, there: frozenset[str]) -> Asleep | None:
    configuration = sleepy(home, 0.0, 0.01)
    conversation = fake(silent)
    reloading = Reloading(
        configuration=configuration,
        hangups=hung_up(configuration.path, None),
        sessions=conversation.sessions,
        rewatch=ignored,
    )
    with anyio.move_on_after(1.0):
        return await serve(conversation, configuration.loaded.settings, language_pack("en"), reloading, there)
    return None


@pytest.mark.anyio
async def test_a_bridge_started_asleep_is_not_woken_by_whoever_was_there_when_it_fell_asleep(home: Path) -> None:
    assert not await slept_among(home, frozenset({"loopback"}))


@pytest.mark.anyio
async def test_settings_reloaded_while_asleep_are_taken_at_the_next_wake(home: Path) -> None:
    configuration = sleepy(home, 60.0)
    text = toml_of(home, *launch(SAYING_GOODBYE)).replace("visits = [0.0]", "visits = [60.0]")
    conversation = fake(silent)
    reloading = Reloading(
        configuration=configuration,
        hangups=hung_up(configuration.path, text),
        sessions=conversation.sessions,
        rewatch=ignored,
    )
    with anyio.move_on_after(1.0):
        _ = await serve(conversation, configuration.loaded.settings, language_pack("en"), reloading, frozenset())
    assert (configuration.loaded.settings.hang_after, conversation.retuned) == (7.0, [])


def visited(home: Path, visits: str) -> str:
    return toml_of(home, *launch(SAYING_GOODBYE)).replace("visits = [0.0]", f"visits = [{visits}]")


async def reloaded_asleep(home: Path, text: str, configuration: Configuration | None = None) -> Asleep | None:
    configuration = configuration or sleepy(home, 60.0)
    conversation = fake(silent)
    reloading = Reloading(
        configuration=configuration,
        hangups=hung_up(configuration.path, text),
        sessions=conversation.sessions,
        rewatch=ignored,
    )
    with anyio.move_on_after(1.0):
        return await serve(conversation, configuration.loaded.settings, language_pack("en"), reloading, frozenset())
    return None


@pytest.mark.anyio
async def test_a_transport_changed_while_asleep_starts_the_bridge_again(home: Path) -> None:
    assert await reloaded_asleep(home, visited(home, "30.0"))


MUMBLE_TABLE: Final = {"host": "voice.example.org", "password": "secret", "server_certificate": "/etc/aican/server.pem"}


def allowing_mumble(home: Path) -> Configuration:
    file = {
        **sleepy(home, 60.0).loaded.file,
        "transport": {
            "adapter": "loopback",
            "allowed": ["loopback", "mumble"],
            "loopback": {"visits": [60.0]},
            "mumble": MUMBLE_TABLE,
        },
    }
    return Configuration(path=home / "config.toml", loaded=Loaded(settings=settings_of(file), file=file))


def switching_to_mumble(home: Path) -> str:
    table = "\n".join(f'{key} = "{value}"' for key, value in MUMBLE_TABLE.items())
    allowed = f'allowed = ["loopback", "mumble"]\n[transport.mumble]\n{table}\n[transport.loopback]'
    return choosing(home, "mumble").replace("[transport.loopback]", allowed, 1)


@pytest.mark.anyio
async def test_another_allowed_transport_reloaded_while_asleep_starts_the_bridge_again(home: Path) -> None:
    assert await reloaded_asleep(home, switching_to_mumble(home), allowing_mumble(home))


@pytest.mark.anyio
async def test_a_reload_that_keeps_the_transport_leaves_the_bridge_asleep(home: Path) -> None:
    assert not await reloaded_asleep(home, visited(home, "60.0"))


@pytest.mark.anyio
async def test_another_setting_that_needs_a_restart_leaves_the_bridge_asleep(home: Path) -> None:
    assert not await reloaded_asleep(home, visited(home, "60.0").replace('language = "en"', 'language = "fr"'))


class RelaunchedError(Exception):
    def __init__(self, arguments: tuple[str, ...], environment: Environment) -> None:
        super().__init__(arguments)
        self.arguments: tuple[str, ...] = arguments
        self.environment: Environment = environment


def relaunched(_program: str, arguments: tuple[str, ...], environment: Environment, /) -> Never:
    raise RelaunchedError(arguments, environment)


def rewriting(config: Path, text: str) -> Talk:
    async def rewrite(_conversation: FakeConversation, side: AssistantSide) -> None:
        _ = await anyio.Path(config).write_text(text, encoding="utf-8")
        side.worked(AssistantIdle())

    return rewrite


def asleep_after(home: Path, talk: Talk) -> tuple[str, ...]:
    config = home / "config.toml"
    text = toml_of(home, *launch(SAYING_GOODBYE)).replace("visits = [0.0]", "visits = [0.0, 0.01]")
    _ = config.write_text(f"{text}[standby]\nafter = 0.01\n", encoding="utf-8")
    with pytest.raises(RelaunchedError) as relaunch:
        main(["--config", str(config)], relaunched, fake(talk))
    return relaunch.value.arguments


def relaunched_among_those_there(home: Path) -> Environment:
    config = home / "config.toml"
    _ = config.write_text(toml_of(home, *launch(SAYING_GOODBYE)), encoding="utf-8")
    with pytest.raises(RelaunchedError) as relaunch:
        main(["--config", str(config)], relaunched, fake(confirming_the_end))
    return relaunch.value.environment


def choosing(home: Path, transport: str) -> str:
    return toml_of(home, *launch(SAYING_GOODBYE)).replace('adapter = "loopback"', f'adapter = "{transport}"')


def test_a_bridge_that_goes_to_sleep_is_launched_again_as_the_service_launches_it(home: Path) -> None:
    config = home / "config.toml"
    scripts = Path(sysconfig.get_path("scripts"))
    assert asleep_after(home, silent) == (str(scripts / "aican-bridge"), "--config", str(config))


def test_a_bridge_that_goes_to_sleep_is_launched_again_knowing_who_was_there(home: Path) -> None:
    assert relaunched_among_those_there(home)[ASLEEP_AMONG] == '["loopback"]'


def test_a_bridge_that_goes_to_sleep_is_launched_as_its_current_settings_file_declares(home: Path) -> None:
    config = home / "config.toml"
    assert asleep_after(home, rewriting(config, choosing(home, "pipewire")))[0] == "pw-jack"


def test_a_bridge_whose_settings_are_refused_when_it_goes_to_sleep_ends(home: Path) -> None:
    config = home / "config.toml"
    with pytest.raises(SystemExit, match="nothing started"):
        _ = asleep_after(home, rewriting(config, '[transport]\nadapter = ""\n'))
