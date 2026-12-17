from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from typing import Final, override

import anyio
import pytest
from aican_grammar.ports import Grammar, GrammarAdapter, Recognizer
from aican_grammar.vocabulary import Intent as HeardIntent
from aican_grammar.vocabulary import Vocabulary
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.events import Event, Ready, Starting, Stopped
from aican_kernel.problems import Problem
from aican_local_control.choices import KeptOn, TransportChoice
from aican_local_control.ports import LocalControl, LocalControlAdapter, Orders, Unreached
from aican_tool_call import ports
from aican_tool_watch.ports import ToolWatch as ToolWatchPort
from aican_tool_watch.ports import ToolWatchAdapter, Watching
from aican_tool_watch.tools import Tool as WatchedTool
from anyio.abc import TaskStatus

from aican.configuration.settings import GrammarSettings, LocalControlSettings, ToolCallsSettings, ToolWatchSettings
from aican.entrypoints.control.orders import (
    AskedOfTheConversation,
    Calling,
    Players,
    Recognizing,
    controlled,
    no_grammar,
    opened_grammar,
    opened_local_control,
    opened_tool_watch,
    recognizing,
    standards_of,
    switched_to,
    vocabulary_of,
    watched,
    watched_tools,
)
from aican.entrypoints.control.tool_calls import Carrying, tool_calls_of
from aican.entrypoints.lifecycle import Draining, switched
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Intent
from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, Repertoire, ToolCommands
from aican.features.control.abilities.recognize_orders.domain.standards import (
    Aim,
    Level,
    RestoredFrom,
    UndoneBy,
    standard_domains,
)
from aican.features.control.abilities.serve_tools.domain.one_instance import Presence
from aican.features.control.abilities.serve_tools.domain.ports import NoOpening
from aican.features.control.abilities.take_orders.domain.orders import Notification, Terms
from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
from aican.features.control.domain.calls import Call
from aican.features.control.domain.ports import Done, Failed
from aican.features.control.domain.running import Running
from aican.features.conversation.domain.turn_taking import CutAsked, NotificationAsked, PauseAsked, ResumeAsked
from aican.features.conversation.domain.turn_taking import Event as TurnEvent

pytestmark = pytest.mark.anyio

DRAINING = Draining(port="tool_calls", after=60.0)


PLAYER = "org.mpris.MediaPlayer2.Player"
PAUSE: Final[dict[str, object]] = {
    "kind": "dbus-method",
    "destination": "org.mpris.MediaPlayer2.player",
    "path": "/org/mpris/MediaPlayer2",
    "interface": PLAYER,
    "member": "Pause",
    "signature": "",
    "returns": "",
}


TOOLS = (
    ToolCommands(
        alias="Player",
        commands=(
            Command(name=f"{PLAYER}.Pause", title="Pause", action=PAUSE, parameters={"type": "object"}, orderable=True),
        ),
        auto={},
        undo={},
        orders={},
    ),
)


BARE = (ToolCommands(alias="Notes", commands=(), auto={}, undo={}, orders={}),)
STANDARDS = standards_of(tool_calls_of(ToolCallsSettings()).values())


def repertoire(*tools: ToolCommands) -> Repertoire:
    return Repertoire(tools=tools, standards=STANDARDS)


@dataclass(slots=True)
class Published:
    events: list[Event] = field(default_factory=list[Event])

    async def __call__(self, event: Event, /) -> None:
        self.events.append(event)


@dataclass(slots=True)
class Log:
    entries: list[str] = field(default_factory=list[str])


class Described:
    @property
    def schema(self) -> Schema:
        return {"properties": {}}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []


@dataclass(frozen=True, slots=True)
class Control:
    log: Log

    async def serve(self, _orders: Orders, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        self.log.entries.append("serving")
        task_status.started()
        try:
            await anyio.sleep_forever()
        finally:
            self.log.entries.append("served")

    async def pause_listening(self) -> Unreached | None:
        return Unreached(reason="this fake serves only")

    async def resume_listening(self) -> Unreached | None:
        return Unreached(reason="this fake serves only")

    async def choose_transport(self, _name: str, /) -> Unreached:
        return Unreached(reason="this fake serves only")


@dataclass(frozen=True, slots=True)
class ControlAdapter(Described, LocalControlAdapter):
    log: Log
    broken: bool = False

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[LocalControl]:
        if self.broken:
            message = "no bus"
            raise OSError(message)
        yield Control(self.log)


class Watcher:
    async def serve(
        self,
        tools: tuple[WatchedTool, ...],
        watching: Watching,
        /,
        *,
        task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED,
    ) -> None:
        watching.appeared(tools[0].alias, "the player", declared=True)
        task_status.started()
        await anyio.sleep_forever()


class WatchAdapter(Described, ToolWatchAdapter):
    @override
    def watches(self, tool: WatchedTool, /) -> bool:
        return bool(tool.actions)

    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolWatchPort]:
        yield Watcher()


class Heard:
    @property
    def sentences(self) -> tuple[str, ...]:
        return ("pause Player",)

    def __call__(self, text: str, /) -> HeardIntent | None:
        return (
            HeardIntent(channel=None, name="HassMediaPause", tool="Player", slots=())
            if text == "pause Player"
            else None
        )


class Built:
    def built(self, _vocabulary: Vocabulary, /) -> Recognizer:
        return Heard()


class FakeGrammarAdapter(Described, GrammarAdapter):
    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[Grammar]:
        yield Built()


CHANNEL_WORDS: Final = {"programs": ("music",), "alarm": ("alarm",)}


def vocabulary() -> Vocabulary:
    found = vocabulary_of("en", {}, CHANNEL_WORDS, repertoire(*TOOLS))
    assert found is not None
    return found


def watchable() -> tuple[WatchedTool, ...]:
    return watched_tools(ToolWatchSettings(), TOOLS)


class NoOrder:
    def cut(self) -> None: ...
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    def notify(self, _sentence: str, _kind: str, /) -> None: ...
    async def choose_transport(self, name: str, /) -> TransportChoice:
        return KeptOn(transport=name, reason="this fake takes no order")


TEA: Final = Terms(expires_after=60.0, uninterruptible_for=3.0)


async def asked() -> list[TurnEvent]:
    sending, receiving = anyio.create_memory_object_stream[TurnEvent](2)
    with sending, receiving:
        bridge = AskedOfTheConversation(events=sending)
        bridge.cut()
        bridge.notify(Notification(sentence="Tea.", kind="timer", terms=TEA))
        return [await receiving.receive(), await receiving.receive()]


async def test_what_a_program_asks_reaches_the_conversation() -> None:
    cut, notified = await asked()
    assert isinstance(cut, CutAsked)
    assert notified == NotificationAsked(sentence="Tea.", kind="timer", expires_after=60.0, uninterruptible_for=3.0)


async def test_a_pause_and_a_resume_a_program_asks_reach_the_conversation() -> None:
    sending, receiving = anyio.create_memory_object_stream[TurnEvent](2)
    with sending, receiving:
        bridge = AskedOfTheConversation(events=sending)
        bridge.pause()
        bridge.resume()
        paused, resumed = await receiving.receive(), await receiving.receive()
    assert (paused, isinstance(resumed, ResumeAsked)) == (PauseAsked(spoken=False), True)


async def test_a_local_control_serves_while_it_is_held_and_says_its_lifecycle() -> None:
    log, published = Log(), Published()
    async with controlled(ControlAdapter(log), {}, NoOrder(), published):
        log.entries.append("held")
    assert log.entries == ["serving", "held", "served"]
    assert [type(event) for event in published.events] == [Starting, Ready, Stopped]


async def test_a_local_control_that_cannot_start_leaves_the_running_one(caplog: pytest.LogCaptureFixture) -> None:
    log = Log()
    async with switched(nullcontext(None), DRAINING) as switch:
        assert await switched_to(switch, lambda: controlled(ControlAdapter(log), {}, NoOrder(), Published()), "off")
        broken = controlled(ControlAdapter(log, broken=True), {}, NoOrder(), Published())
        assert not await switched_to(switch, lambda: broken, "local control is off")
        assert log.entries == ["serving"]
    assert "local control is off: no bus" in caplog.text


def test_tools_with_no_command_on_the_bus_are_not_watched() -> None:
    assert (watched_tools(ToolWatchSettings(), ()), watched_tools(ToolWatchSettings(), BARE)) == ((), ())


def test_a_tool_with_a_command_on_the_bus_is_watched_by_its_commands() -> None:
    assert watchable() == (WatchedTool(alias="Player", actions=(PAUSE,)),)


def test_no_vocabulary_is_made_when_no_tool_follows_a_standard_and_no_order_of_level_is_worded() -> None:
    assert (
        vocabulary_of("en", {}, CHANNEL_WORDS, repertoire()),
        vocabulary_of("en", {}, CHANNEL_WORDS, repertoire(*BARE)),
    ) == (None, None)


def test_a_vocabulary_is_made_for_the_orders_of_level_even_without_a_tool() -> None:
    assert vocabulary_of("en", {"speak_louder": ("speak louder",)}, CHANNEL_WORDS, repertoire()) == Vocabulary(
        language="en",
        sentences={"speak_louder": ("speak louder",)},
        domains=standard_domains(STANDARDS),
        names=(),
        channels=CHANNEL_WORDS,
    )


def test_a_vocabulary_is_made_for_the_order_to_resume_even_without_a_tool() -> None:
    assert vocabulary_of("en", {"resume": ("let's resume",)}, CHANNEL_WORDS, repertoire()) is not None


def test_an_order_of_level_with_no_sentence_makes_no_vocabulary_without_a_tool() -> None:
    assert vocabulary_of("en", {"speak_louder": ()}, CHANNEL_WORDS, repertoire()) is None


def test_a_sentence_of_a_tool_order_makes_no_vocabulary_without_a_tool() -> None:
    assert vocabulary_of("en", {"stop": ("stop {name}",)}, CHANNEL_WORDS, repertoire()) is None


def test_the_vocabulary_names_the_channels_in_the_words_of_the_language() -> None:
    assert vocabulary().channels == CHANNEL_WORDS


def test_the_vocabulary_names_the_tools_with_their_domains() -> None:
    assert [(each.alias, each.domains) for each in vocabulary().names] == [("Player", ("media_player",))]


async def test_the_players_are_those_the_watch_in_place_sees() -> None:
    async with switched(nullcontext[ToolWatch | None](None), DRAINING) as switch:
        players = Players(switch=switch)
        before = players()
        _ = await switched_to(switch, lambda: watched(WatchAdapter(), {}, watchable(), Published()), "off")
        after = players()
    assert (before, after) == (
        (),
        (Running(alias="Player", name="the player", active=False, rank=None, main=True),),
    )


async def heard(texts: Mapping[str, bool]) -> list[Intent | None]:
    async with switched(no_grammar(), DRAINING) as switch:
        recognize = Recognizing(switch=switch)
        before = [recognize(text) for text, grammar in texts.items() if not grammar]
        _ = await switched_to(switch, lambda: recognizing(FakeGrammarAdapter(), {}, vocabulary(), Published()), "off")
        return [*before, *(recognize(text) for text, grammar in texts.items() if grammar)]


async def test_orders_are_heard_once_a_grammar_is_in_place() -> None:
    assert await heard({"pause Player ": False, "pause Player": True, "hello": True}) == [
        None,
        Intent(channel=None, name="HassMediaPause", tool="Player", slots=()),
        None,
    ]


async def spelled_out() -> tuple[tuple[str, ...], tuple[str, ...]]:
    async with switched(no_grammar(), DRAINING) as switch:
        recognize = Recognizing(switch=switch)
        before = recognize.sentences
        _ = await switched_to(switch, lambda: recognizing(FakeGrammarAdapter(), {}, vocabulary(), Published()), "off")
        return before, recognize.sentences


async def test_the_sentences_of_the_orders_are_those_of_the_grammar_in_place() -> None:
    assert await spelled_out() == ((), ("pause Player",))


async def test_the_local_control_the_settings_name_is_opened_with_its_lifecycle_told() -> None:
    published = Published()
    async with opened_local_control(LocalControlSettings(adapter="none"), NoOrder(), published):
        pass
    assert [type(event) for event in published.events] == [Starting, Ready, Stopped]


async def test_a_tool_watch_that_is_not_installed_cannot_be_opened() -> None:
    with pytest.raises(LookupError, match="inotify"):
        _ = opened_tool_watch(ToolWatchSettings(adapter="inotify"), watchable(), Published())


async def test_a_grammar_that_is_not_installed_cannot_be_opened() -> None:
    with pytest.raises(LookupError, match="rasa"):
        _ = opened_grammar(GrammarSettings(adapter="rasa"), vocabulary(), Published())


SEEK = Call(action={"kind": "seek"}, parameters={"required": ["Offset"]}, arguments={"Offset": 5}, instance="vlc")
ACTIONS: Final = (SEEK.action,)


@dataclass(slots=True)
class Calls:
    outcome: ports.Outcome
    seen: ports.Presence | ports.Failed = field(default_factory=lambda: ports.Failed(reason="unreachable"))
    opening: ports.Outcome | ports.NoOpening = field(default_factory=ports.NoOpening)
    asked: list[object] = field(default_factory=list[object])

    async def call(self, call: ports.Call, /) -> ports.Outcome:
        self.asked.append(call)
        return self.outcome

    async def presence(self, actions: tuple[ports.Action, ...], /) -> ports.Presence | ports.Failed:
        self.asked.append(actions)
        return self.seen

    async def taken(self, name: str, /) -> ports.Outcome:
        self.asked.append(name)
        return self.outcome

    async def open_targets(
        self, actions: tuple[ports.Action, ...], targets: tuple[str, ...], /
    ) -> ports.Outcome | ports.NoOpening:
        self.asked.append((actions, targets))
        return self.opening


async def carried_by[T](calls: Carrying, asked: Callable[[Calling], Awaitable[T]]) -> T:
    async with switched(nullcontext(calls), DRAINING) as switch:
        return await asked(Calling(switch))


@dataclass(slots=True)
class Hanging(Calls):
    reached: anyio.Event = field(default_factory=anyio.Event)

    @override
    async def call(self, call: ports.Call, /) -> ports.Outcome:
        return await self._hung(call)

    @override
    async def presence(self, actions: tuple[ports.Action, ...], /) -> ports.Presence | ports.Failed:
        return await self._hung(actions)

    @override
    async def taken(self, name: str, /) -> ports.Outcome:
        return await self._hung(name)

    @override
    async def open_targets(
        self, actions: tuple[ports.Action, ...], targets: tuple[str, ...], /
    ) -> ports.Outcome | ports.NoOpening:
        return await self._hung((actions, targets))

    async def _hung(self, asked: object) -> ports.Failed:
        self.asked.append(asked)
        self.reached.set()
        await anyio.sleep_forever()
        return ports.Failed(reason="never")


async def replaced_during(asked: Callable[[Calling], Awaitable[object]]) -> list[object]:
    outcomes: list[object] = []
    hurried = Draining(port="tool_calls", after=0.01)
    hanging = Hanging(ports.Done(value=None))
    async with switched(nullcontext[Carrying](hanging), hurried) as switch, anyio.create_task_group() as tasks:

        async def called() -> None:
            outcomes.append(await asked(Calling(switch)))

        _ = tasks.start_soon(called)
        await hanging.reached.wait()
        await switch.switch(nullcontext[Carrying](Calls(ports.Done(value=None))))
    return outcomes


CUTTING: Final[Mapping[str, Callable[[Calling], Awaitable[object]]]] = {
    "a call": lambda calling: calling.call(SEEK),
    "a look": lambda calling: calling.presence(ACTIONS),
    "a wait": lambda calling: calling.taken("vlc"),
    "an opening": lambda calling: calling.open_targets(ACTIONS, ("/a.ogg",)),
}


@pytest.mark.parametrize("asked", CUTTING.values(), ids=CUTTING.keys())
async def test_what_a_reload_cuts_past_the_delay_fails_and_says_why(
    asked: Callable[[Calling], Awaitable[object]],
) -> None:
    assert await replaced_during(asked) == [Failed(reason="cut: the tool_calls was replaced by a reload")]


async def test_a_call_is_carried_as_it_is() -> None:
    calls = Calls(ports.Done(value=0.5))
    outcome = await carried_by(calls, lambda calling: calling.call(SEEK))
    carried = ports.Call(
        action=SEEK.action, parameters=SEEK.parameters, arguments=SEEK.arguments, instance=SEEK.instance
    )
    assert (outcome, calls.asked) == (Done(value=0.5), [carried])


async def test_a_call_that_fails_says_why() -> None:
    calls = Calls(ports.Failed(reason="not running"))
    assert await carried_by(calls, lambda calling: calling.call(SEEK)) == Failed(reason="not running")


async def test_a_tool_is_looked_for_by_its_commands() -> None:
    calls = Calls(ports.Done(value=None), seen=ports.Presence(name="vlc", running=True, strays=("vlc2",)))
    presence = await carried_by(calls, lambda calling: calling.presence(ACTIONS))
    assert (presence, calls.asked) == (Presence(name="vlc", running=True, strays=("vlc2",)), [ACTIONS])


async def test_a_tool_that_cannot_be_looked_for_says_why() -> None:
    calls = Calls(ports.Done(value=None))
    assert await carried_by(calls, lambda calling: calling.presence(ACTIONS)) == Failed(reason="unreachable")


async def test_a_tool_is_waited_for_by_its_name() -> None:
    calls = Calls(ports.Done(value=None))
    outcome = await carried_by(calls, lambda calling: calling.taken("vlc"))
    assert (outcome, calls.asked) == (Done(value=None), ["vlc"])


async def test_targets_are_opened_through_the_commands_of_the_tool() -> None:
    calls = Calls(ports.Done(value=None), opening=ports.Done(value=None))
    outcome = await carried_by(calls, lambda calling: calling.open_targets(ACTIONS, ("/a.ogg",)))
    assert (outcome, calls.asked) == (Done(value=None), [(ACTIONS, ("/a.ogg",))])


async def test_targets_no_command_opens_are_told_so() -> None:
    calls = Calls(ports.Done(value=None))
    assert await carried_by(calls, lambda calling: calling.open_targets(ACTIONS, ("/a.ogg",))) == NoOpening()


async def unheard(_event: Event, /) -> None:
    return None


def test_the_standards_of_the_adapter_become_those_of_the_core() -> None:
    orders = {f"{each.prefix}.{order.command}": order for each in STANDARDS for order in each.orders}
    volume = orders[f"{PLAYER}.Volume.Set"]
    assert (volume.aim, volume.level) == (
        Aim.LATEST_ACTIVE,
        Level(slot="volume_level", scale=0.01, parameter="value"),
    )


def test_the_ways_to_undo_of_the_adapter_name_whole_commands_in_the_core() -> None:
    assert {order.command: order.undoing for order in STANDARDS[0].orders} == {
        "Pause": UndoneBy(command=f"{PLAYER}.Play"),
        "Play": UndoneBy(command=f"{PLAYER}.Pause"),
        "PlayPause": UndoneBy(command=f"{PLAYER}.PlayPause"),
        "Next": UndoneBy(command=f"{PLAYER}.Previous"),
        "Previous": UndoneBy(command=f"{PLAYER}.Next"),
        "Volume.Set": RestoredFrom(command=f"{PLAYER}.Volume.Get", parameter="value"),
        "Stop": None,
    }


def test_an_order_without_a_level_has_none() -> None:
    assert STANDARDS[0].orders[0].level is None
