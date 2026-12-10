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
from aican_local_control.ports import LocalControl, LocalControlAdapter, Orders
from aican_tool_call import ports
from aican_tool_watch.ports import ToolWatch as ToolWatchPort
from aican_tool_watch.ports import ToolWatchAdapter, Watching
from anyio.abc import TaskStatus

from aican.configuration.settings import GrammarSettings, LocalControlSettings, ToolCallsSettings, ToolWatchSettings
from aican.entrypoints.lifecycle import Draining, switched
from aican.entrypoints.orders import (
    AskedOfTheConversation,
    Calling,
    Players,
    Recognizing,
    controlled,
    no_grammar,
    opened_grammar,
    opened_local_control,
    opened_tool_calls,
    opened_tool_watch,
    recognizing,
    switched_to,
    vocabulary_of,
    watched,
    watched_tools,
)
from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Intent,
    ToolCommands,
    standard_domains,
)
from aican.features.control.abilities.take_orders.domain.orders import Notification
from aican.features.control.abilities.watch_tools.implementation.tool_watch import ToolWatch
from aican.features.control.domain.action import DbusMethod, DbusProperty
from aican.features.control.domain.calls import MethodCall, PropertyRead, PropertyWrite
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.running import Running
from aican.features.conversation.domain.turn_taking import CutAsked, NotificationAsked
from aican.features.conversation.domain.turn_taking import Event as TurnEvent

pytestmark = pytest.mark.anyio

DRAINING = Draining(port="tool_calls", after=60.0)


PLAYER = "org.mpris.MediaPlayer2.Player"
PAUSE = DbusMethod(
    destination="org.mpris.MediaPlayer2.player",
    path="/org/mpris/MediaPlayer2",
    interface=PLAYER,
    member="Pause",
    signature="",
    returns="",
)


TOOLS = (
    ToolCommands(
        alias="Player",
        commands=(Command(name=f"{PLAYER}.Pause", title="Pause", action=PAUSE),),
        declared_direct=frozenset(),
        removed_direct=frozenset(),
    ),
)


BARE = (ToolCommands(alias="Notes", commands=(), declared_direct=frozenset(), removed_direct=frozenset()),)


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
    async def serve(self, watching: Watching, /, *, task_status: TaskStatus[None] = anyio.TASK_STATUS_IGNORED) -> None:
        _ = watching.owner_changed("org.mpris.MediaPlayer2.player", ":1.1", fresh=False)
        task_status.started()
        await anyio.sleep_forever()


class WatchAdapter(Described, ToolWatchAdapter):
    @override
    @asynccontextmanager
    async def opened(self, _section: Section, _context: Context, /) -> AsyncGenerator[ToolWatchPort]:
        yield Watcher()


class Heard:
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
    found = vocabulary_of("en", {}, CHANNEL_WORDS, TOOLS)
    assert found is not None
    return found


def watch() -> ToolWatch:
    found = watched_tools(TOOLS)
    assert found is not None
    return found


class NoOrder:
    def cut(self) -> None: ...
    def notify(self, _sentence: str, _kind: str, /) -> None: ...


async def asked() -> list[TurnEvent]:
    sending, receiving = anyio.create_memory_object_stream[TurnEvent](2)
    with sending, receiving:
        bridge = AskedOfTheConversation(events=sending)
        bridge.cut()
        bridge.notify(Notification(sentence="Tea.", kind="timer", expires_after=60.0))
        return [await receiving.receive(), await receiving.receive()]


async def test_what_a_program_asks_reaches_the_conversation() -> None:
    cut, notified = await asked()
    assert isinstance(cut, CutAsked)
    assert notified == NotificationAsked(sentence="Tea.", kind="timer", expires_after=60.0)


async def test_a_local_control_serves_while_it_is_held_and_says_its_lifecycle() -> None:
    log, published = Log(), Published()
    async with controlled(ControlAdapter(log), {}, NoOrder(), published):
        log.entries.append("held")
    assert log.entries == ["serving", "held", "served"]
    assert [type(event) for event in published.events] == [Starting, Ready, Stopped]


async def test_a_local_control_that_cannot_start_leaves_the_running_one(caplog: pytest.LogCaptureFixture) -> None:
    log = Log()
    async with switched(nullcontext(None), DRAINING) as switch:
        assert await switched_to(switch, controlled(ControlAdapter(log), {}, NoOrder(), Published()), "off")
        broken = controlled(ControlAdapter(log, broken=True), {}, NoOrder(), Published())
        assert not await switched_to(switch, broken, "local control is off")
        assert log.entries == ["serving"]
    assert "local control is off: no bus" in caplog.text


def test_tools_with_no_command_on_the_bus_are_not_watched() -> None:
    assert (watched_tools(()), watched_tools(BARE)) == (None, None)


def test_no_vocabulary_is_made_when_no_tool_follows_a_standard_and_no_order_of_level_is_worded() -> None:
    assert (vocabulary_of("en", {}, CHANNEL_WORDS, ()), vocabulary_of("en", {}, CHANNEL_WORDS, BARE)) == (None, None)


def test_a_vocabulary_is_made_for_the_orders_of_level_even_without_a_tool() -> None:
    assert vocabulary_of("en", {"speak_louder": ("speak louder",)}, CHANNEL_WORDS, ()) == Vocabulary(
        language="en",
        sentences={"speak_louder": ("speak louder",)},
        domains=standard_domains(),
        names=(),
        channels=CHANNEL_WORDS,
    )


def test_an_order_of_level_with_no_sentence_makes_no_vocabulary_without_a_tool() -> None:
    assert vocabulary_of("en", {"speak_louder": ()}, CHANNEL_WORDS, ()) is None


def test_a_sentence_of_a_tool_order_makes_no_vocabulary_without_a_tool() -> None:
    assert vocabulary_of("en", {"stop": ("stop {name}",)}, CHANNEL_WORDS, ()) is None


def test_the_vocabulary_names_the_channels_in_the_words_of_the_language() -> None:
    assert vocabulary().channels == CHANNEL_WORDS


def test_the_vocabulary_names_the_tools_with_their_domains() -> None:
    assert [(each.alias, each.domains) for each in vocabulary().names] == [("Player", ("media_player",))]


async def test_the_players_are_those_the_watch_in_place_sees() -> None:
    async with switched(nullcontext[ToolWatch | None](None), DRAINING) as switch:
        players = Players(switch=switch)
        before = players()
        _ = await switched_to(switch, watched(WatchAdapter(), {}, watch(), Published()), "off")
        after = players()
    assert (before, after) == (
        (),
        (Running(alias="Player", name="org.mpris.MediaPlayer2.player", active=False, rank=None),),
    )


async def heard(texts: Mapping[str, bool]) -> list[Intent | None]:
    async with switched(no_grammar(), DRAINING) as switch:
        recognize = Recognizing(switch=switch)
        before = [recognize(text) for text, grammar in texts.items() if not grammar]
        _ = await switched_to(switch, recognizing(FakeGrammarAdapter(), {}, vocabulary(), Published()), "off")
        return [*before, *(recognize(text) for text, grammar in texts.items() if grammar)]


async def test_orders_are_heard_once_a_grammar_is_in_place() -> None:
    assert await heard({"pause Player ": False, "pause Player": True, "hello": True}) == [
        None,
        Intent(channel=None, name="HassMediaPause", tool="Player", slots=()),
        None,
    ]


async def test_the_local_control_the_settings_name_is_opened_with_its_lifecycle_told() -> None:
    published = Published()
    async with opened_local_control(LocalControlSettings(adapter="none"), NoOrder(), published):
        pass
    assert [type(event) for event in published.events] == [Starting, Ready, Stopped]


async def test_a_tool_watch_that_is_not_installed_cannot_be_opened() -> None:
    with pytest.raises(LookupError, match="inotify"):
        _ = opened_tool_watch(ToolWatchSettings(adapter="inotify"), watch(), Published())


async def test_a_grammar_that_is_not_installed_cannot_be_opened() -> None:
    with pytest.raises(LookupError, match="rasa"):
        _ = opened_grammar(GrammarSettings(adapter="rasa"), vocabulary(), Published())


SEEK = DbusMethod(destination="org.vlc", path="/player", interface="Player", member="Seek", signature="x", returns="")


VOLUME = DbusProperty(
    destination="org.vlc", path="/player", interface="Player", property="Volume", signature="d", operation="get"
)


CARRIED = ports.Property(destination="org.vlc", path="/player", interface="Player", name="Volume", signature="d")


@dataclass(slots=True)
class Calls:
    outcome: ports.Outcome
    asked: list[object] = field(default_factory=list[object])

    async def call(self, method: ports.Method, values: tuple[object, ...], /) -> ports.Outcome:
        self.asked.append((method, values))
        return self.outcome

    async def read(self, read: ports.Property, /) -> ports.Outcome:
        self.asked.append(read)
        return self.outcome

    async def write(self, written: ports.Property, value: object, /) -> ports.Outcome:
        self.asked.append((written, value))
        return self.outcome


async def carried_by(calls: ports.ToolCalls, asked: Callable[[Calling], Awaitable[Outcome]]) -> Outcome:
    async with switched(nullcontext(calls), DRAINING) as switch:
        return await asked(Calling(switch))


@dataclass(slots=True)
class Hanging(Calls):
    reached: anyio.Event = field(default_factory=anyio.Event)

    @override
    async def call(self, method: ports.Method, values: tuple[object, ...], /) -> ports.Outcome:
        self.reached.set()
        await anyio.sleep_forever()
        return await super().call(method, values)


async def called_while_replaced() -> list[Outcome]:
    outcomes: list[Outcome] = []
    hurried = Draining(port="tool_calls", after=0.01)
    hanging = Hanging(ports.Done(value=None))
    async with switched(nullcontext[ports.ToolCalls](hanging), hurried) as switch, anyio.create_task_group() as tasks:

        async def called() -> None:
            outcomes.append(await Calling(switch).call(MethodCall(action=SEEK, values=(5,))))

        _ = tasks.start_soon(called)
        await hanging.reached.wait()
        await switch.switch(nullcontext[ports.ToolCalls](Calls(ports.Done(value=None))))
    return outcomes


async def test_a_call_cut_by_a_reload_past_the_delay_fails_and_says_why() -> None:
    assert await called_while_replaced() == [Failed(reason="cut: the tool_calls was replaced by a reload")]


async def test_a_method_of_the_bridge_is_carried_with_its_values() -> None:
    calls = Calls(ports.Done(value=None))
    outcome = await carried_by(calls, lambda bus: bus.call(MethodCall(action=SEEK, values=(5,))))
    method = ports.Method(
        destination="org.vlc", path="/player", interface="Player", member="Seek", signature="x", returns=""
    )
    assert (outcome, calls.asked) == (Done(value=None), [(method, (5,))])


async def test_a_property_read_comes_back_with_its_value() -> None:
    calls = Calls(ports.Done(value=0.5))
    outcome = await carried_by(calls, lambda bus: bus.read(PropertyRead(action=VOLUME)))
    assert (outcome, calls.asked) == (Done(value=0.5), [CARRIED])


async def test_a_write_that_fails_says_why() -> None:
    calls = Calls(ports.Failed(reason="not running"))
    outcome = await carried_by(calls, lambda bus: bus.write(PropertyWrite(action=VOLUME, value=1.0)))
    assert (outcome, calls.asked) == (Failed(reason="not running"), [(CARRIED, 1.0)])


async def unheard(_event: Event, /) -> None:
    return None


async def test_the_adapter_the_settings_name_is_opened() -> None:
    async with opened_tool_calls(ToolCallsSettings(), 5.0, unheard) as calls:
        assert isinstance(calls, ports.ToolCalls)
