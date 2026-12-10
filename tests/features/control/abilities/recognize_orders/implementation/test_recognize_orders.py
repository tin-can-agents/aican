from dataclasses import dataclass, field, replace
from typing import Final

import pytest

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Command,
    Intent,
    LimitReached,
    NotAnOrder,
    OnChannel,
    Order,
    Recognition,
    ToolCommands,
    Unnamed,
    Unrunnable,
)
from aican.features.control.abilities.recognize_orders.domain.ports import Grammar
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.domain.action import DbusMethod, DbusProperty
from aican.features.control.domain.calls import MethodCall, PropertyRead, PropertyWrite
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.running import Running

pytestmark = pytest.mark.anyio

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
PAUSE: Final = DbusMethod(
    destination="org.mpris.MediaPlayer2.player",
    path="/org/mpris/MediaPlayer2",
    interface=PLAYER,
    member="Pause",
    signature="",
    returns="",
)
VOLUME: Final = DbusProperty(
    destination="org.mpris.MediaPlayer2.player",
    path="/org/mpris/MediaPlayer2",
    interface=PLAYER,
    property="Volume",
    signature="d",
    operation="set",
)
PLAY: Final = replace(PAUSE, member="Play")
TOOLS: Final = (
    ToolCommands(
        alias="Player",
        commands=(
            Command(name=f"{PLAYER}.Pause", title="Pause", action=PAUSE),
            Command(name=f"{PLAYER}.Play", title="Play", action=PLAY),
            Command(name=f"{PLAYER}.Volume.Set", title="Volume", action=VOLUME),
        ),
        auto={},
    ),
)


@dataclass(frozen=True, slots=True)
class FixedGrammar:
    intent: Intent | None

    def __call__(self, _text: str, /) -> Intent | None:
        return self.intent


@dataclass(slots=True)
class Bus:
    answer: Outcome
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: MethodCall, /) -> Outcome:
        self.received.append(call)
        return self.answer

    async def read(self, read: PropertyRead, /) -> Outcome:
        self.received.append(read)
        return self.answer

    async def write(self, write: PropertyWrite, /) -> Outcome:
        self.received.append(write)
        return self.answer


@dataclass(slots=True)
class Levels:
    moves: bool
    asked: list[tuple[str, bool]] = field(default_factory=list[tuple[str, bool]])

    def __call__(self, channel: str, /, *, louder: bool) -> bool:
        self.asked.append((channel, louder))
        return self.moves


def grammar_of(intent: Intent | None) -> Grammar:
    return FixedGrammar(intent)


def nothing_runs() -> tuple[Running, ...]:
    return ()


def orders(intent: Intent | None, bus: Bus | None = None) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(intent),
        tools=TOOLS,
        bus=bus or Bus(answer=Done(value=None)),
        players=nothing_runs,
        channels={},
        levels=Levels(moves=True),
    )


def recognize(text: str, intent: Intent | None) -> Recognition:
    return orders(intent).recognize(text)


PAUSING: Final = Order(
    alias="Player", command=f"{PLAYER}.Pause", call=MethodCall(action=PAUSE, values=()), undoable=True
)
LOUDER: Final = Order(
    alias="Player", command=f"{PLAYER}.Volume.Set", call=PropertyWrite(action=VOLUME, value=0.5), undoable=True
)


def test_an_order_by_its_title_is_recognised() -> None:
    assert recognize("Player pause", None) == PAUSING


def test_an_order_by_the_grammar_is_recognised() -> None:
    assert (
        recognize("pause the player", Intent(channel=None, name="HassMediaPause", tool="Player", slots=())) == PAUSING
    )


def test_an_intent_that_cannot_run_says_why() -> None:
    assert recognize(
        "next on the player", Intent(channel=None, name="HassMediaNext", tool="Player", slots=())
    ) == Unrunnable(alias="Player", intent="HassMediaNext", reason=f"Player has no accepted command {PLAYER}.Next")


def test_anything_else_is_not_an_order() -> None:
    assert recognize("hello", None) == NotAnOrder()


def test_as_a_text_stage_an_order_is_its_reply() -> None:
    assert orders(None)("Player pause") == PAUSING


def test_as_a_text_stage_an_unnamed_order_is_its_reply() -> None:
    assert orders(Intent(channel=None, name="HassMediaPause", tool=None, slots=()))("pause") == Unnamed(
        intent="HassMediaPause", slots=()
    )


def test_as_a_text_stage_words_that_are_no_order_pass_unchanged() -> None:
    assert orders(None)("hello") == "hello"


UNRUNNABLE_LOG: Final = (
    "direct order: 'next on the player' asks HassMediaNext of Player, which cannot run: "
    f"Player has no accepted command {PLAYER}.Next"
)


def test_a_recognised_order_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("Player pause", None)
    assert caplog.messages == [f"direct order: 'Player pause' is {PLAYER}.Pause of Player"]


def test_an_order_that_cannot_run_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("next on the player", Intent(channel=None, name="HassMediaNext", tool="Player", slots=()))
    assert caplog.messages == [UNRUNNABLE_LOG]


async def test_a_method_order_is_called_on_the_bus() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await orders(None, bus).run(PAUSING)
    assert bus.received == [PAUSING.call]


async def test_a_property_order_is_written_on_the_bus() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await orders(None, bus).run(LOUDER)
    assert bus.received == [LOUDER.call]


async def test_the_outcome_of_the_bus_is_returned() -> None:
    assert await orders(None, Bus(answer=Failed(reason="not running"))).run(PAUSING) == Failed(reason="not running")


PLAYING: Final = (Running(alias="Player", name="org.mpris.MediaPlayer2.player", active=True, rank=None),)
PAUSED: Final = (Running(alias="Player", name="org.mpris.MediaPlayer2.player", active=False, rank=None),)
PAUSE_ALL: Final = Unnamed(intent="HassMediaPause", slots=())
RESUME: Final = Unnamed(intent="HassMediaUnpause", slots=())
NEXT: Final = Unnamed(intent="HassMediaNext", slots=())


@dataclass(slots=True)
class Players:
    running: tuple[Running, ...]

    def __call__(self) -> tuple[Running, ...]:
        return self.running


def unnamed_orders(players: Players, bus: Bus) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(None), tools=TOOLS, bus=bus, players=players, channels={}, levels=Levels(moves=True)
    )


async def paused_then_resumed(answer: Outcome) -> list[object]:
    players = Players(PLAYING)
    bus = Bus(answer=answer)
    direct = unnamed_orders(players, bus)
    _ = await direct.run_unnamed(PAUSE_ALL)
    players.running = PAUSED
    _ = await direct.run_unnamed(RESUME)
    return bus.received


def test_an_unnamed_order_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("pause", Intent(channel=None, name="HassMediaPause", tool=None, slots=()))
    assert caplog.messages == ["direct order: 'pause' is HassMediaPause without the name of a tool"]


async def test_an_unnamed_pause_runs_on_the_tool_that_plays() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await unnamed_orders(Players(PLAYING), bus).run_unnamed(PAUSE_ALL)
    assert bus.received == [MethodCall(action=PAUSE, values=())]


async def test_an_unnamed_order_that_runs_has_no_failure() -> None:
    assert await unnamed_orders(Players(PLAYING), Bus(answer=Done(value=None))).run_unnamed(PAUSE_ALL) is None


async def test_a_resume_runs_on_what_the_bridge_paused() -> None:
    assert await paused_then_resumed(Done(value=None)) == [
        MethodCall(action=PAUSE, values=()),
        MethodCall(action=PLAY, values=()),
    ]


async def test_a_pause_that_failed_is_not_resumed() -> None:
    assert await paused_then_resumed(Failed(reason="refused")) == [MethodCall(action=PAUSE, values=())]


PLAYING_BY_NAME: Final = replace(PAUSING, command=f"{PLAYER}.Play", call=MethodCall(action=PLAY, values=()))


async def paused_by_name_then_resumed(answer: Outcome) -> list[object]:
    players = Players(PLAYING)
    bus = Bus(answer=answer)
    direct = unnamed_orders(players, bus)
    _ = await direct.run_named(PAUSING)
    players.running = PAUSED
    _ = await direct.run_unnamed(RESUME)
    return bus.received


async def test_a_resume_runs_on_what_the_bridge_paused_by_name() -> None:
    assert await paused_by_name_then_resumed(Done(value=None)) == [
        MethodCall(action=PAUSE, values=()),
        MethodCall(action=PLAY, values=()),
    ]


async def test_a_pause_by_name_that_failed_is_not_resumed() -> None:
    assert await paused_by_name_then_resumed(Failed(reason="refused")) == [MethodCall(action=PAUSE, values=())]


async def test_a_resume_leaves_what_the_bridge_played_by_name() -> None:
    players = Players(PLAYING)
    direct = unnamed_orders(players, Bus(answer=Done(value=None)))
    _ = await direct.run_unnamed(PAUSE_ALL)
    players.running = PAUSED
    _ = await direct.run_named(PLAYING_BY_NAME)
    assert await direct.run_unnamed(RESUME) == "the bridge paused no tool that is still paused"


async def test_the_outcome_of_a_named_order_is_returned() -> None:
    direct = unnamed_orders(Players(PLAYING), Bus(answer=Failed(reason="not running")))
    assert await direct.run_named(PAUSING) == Failed(reason="not running")


async def test_an_unnamed_order_that_reaches_no_tool_says_why() -> None:
    bus = Bus(answer=Done(value=None))
    assert await unnamed_orders(Players(PAUSED), bus).run_unnamed(PAUSE_ALL) == "no tool is active"


async def test_an_unnamed_order_that_fails_says_on_which_tool() -> None:
    bus = Bus(answer=Failed(reason="refused"))
    assert await unnamed_orders(Players(PLAYING), bus).run_unnamed(PAUSE_ALL) == "Player: refused"


async def test_an_unnamed_order_a_tool_cannot_run_says_why() -> None:
    bus = Bus(answer=Done(value=None))
    assert await unnamed_orders(Players(PLAYING), bus).run_unnamed(NEXT) == (
        f"Player: Player has no accepted command {PLAYER}.Next"
    )


ON_THE_CHANNEL: Final = frozenset({"Player"})
ELSEWHERE: Final = frozenset({"Clock"})


async def hushed_then_heard(players: Players, bus: Bus, aliases: frozenset[str]) -> list[object]:
    direct = unnamed_orders(players, bus)
    await direct.hush(aliases, hushed=True)
    players.running = PAUSED
    await direct.hush(aliases, hushed=False)
    return bus.received


async def test_a_hushed_channel_pauses_its_tools_that_play() -> None:
    bus = Bus(answer=Done(value=None))
    await unnamed_orders(Players(PLAYING), bus).hush(ON_THE_CHANNEL, hushed=True)
    assert bus.received == [MethodCall(action=PAUSE, values=())]


async def test_a_hushed_channel_leaves_the_tools_of_other_channels_alone() -> None:
    bus = Bus(answer=Done(value=None))
    await unnamed_orders(Players(PLAYING), bus).hush(ELSEWHERE, hushed=True)
    assert bus.received == []


async def test_a_channel_heard_again_resumes_what_its_hush_paused() -> None:
    assert await hushed_then_heard(Players(PLAYING), Bus(answer=Done(value=None)), ON_THE_CHANNEL) == [
        MethodCall(action=PAUSE, values=()),
        MethodCall(action=PLAY, values=()),
    ]


async def test_a_channel_heard_again_leaves_a_tool_paused_by_a_voice_order() -> None:
    players = Players(PLAYING)
    bus = Bus(answer=Done(value=None))
    direct = unnamed_orders(players, bus)
    _ = await direct.run_unnamed(PAUSE_ALL)
    players.running = PAUSED
    await direct.hush(ON_THE_CHANNEL, hushed=False)
    assert bus.received == [MethodCall(action=PAUSE, values=())]


async def test_a_voice_resume_leaves_a_tool_paused_by_a_hush() -> None:
    players = Players(PLAYING)
    direct = unnamed_orders(players, Bus(answer=Done(value=None)))
    await direct.hush(ON_THE_CHANNEL, hushed=True)
    players.running = PAUSED
    assert await direct.run_unnamed(RESUME) == "the bridge paused no tool that is still paused"


async def test_a_hush_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await unnamed_orders(Players(PLAYING), Bus(answer=Done(value=None))).hush(ON_THE_CHANNEL, hushed=True)
    assert caplog.messages[-1] == "hushed channel: HassMediaPause reached org.mpris.MediaPlayer2.player"


async def test_a_hush_that_reaches_no_tool_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await unnamed_orders(Players(PAUSED), Bus(answer=Done(value=None))).hush(ON_THE_CHANNEL, hushed=True)
    assert caplog.messages[-1] == "hushed channel: HassMediaPause reaches no tool: no tool is active"


async def test_a_hush_that_fails_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await unnamed_orders(Players(PLAYING), Bus(answer=Failed(reason="refused"))).hush(ON_THE_CHANNEL, hushed=True)
    assert caplog.messages[-1] == "hushed channel: HassMediaPause failed: Player: refused"


ON_THE_MUSIC: Final = OnChannel(intent="HassMediaPause", channel="programs", slots=())
CHANNELS: Final = {"programs": frozenset({"Player"})}


def channel_orders(players: Players, bus: Bus) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(None), tools=TOOLS, bus=bus, players=players, channels=CHANNELS, levels=Levels(moves=True)
    )


def test_as_a_text_stage_an_order_aimed_at_a_channel_is_its_reply() -> None:
    heard = Intent(name="HassMediaPause", tool=None, channel="programs", slots=())
    assert orders(heard)("pause the music") == ON_THE_MUSIC


def test_an_order_aimed_at_a_channel_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("pause the music", Intent(name="HassMediaPause", tool=None, channel="programs", slots=()))
    assert caplog.messages == ["direct order: 'pause the music' is HassMediaPause aimed at the programs channel"]


async def test_an_order_aimed_at_a_channel_runs_on_its_tools_that_play() -> None:
    bus = Bus(answer=Done(value=None))
    assert await channel_orders(Players(PLAYING), bus).run_on_channel(ON_THE_MUSIC) is None
    assert bus.received == [MethodCall(action=PAUSE, values=())]


async def test_an_order_aimed_at_a_channel_without_tools_says_why() -> None:
    alarm = OnChannel(intent="stop", channel="alarm", slots=())
    bus = Bus(answer=Done(value=None))
    assert await channel_orders(Players(PLAYING), bus).run_on_channel(alarm) == (
        "no tool is declared on the alarm channel"
    )


async def test_a_voice_resume_resumes_what_an_order_aimed_at_a_channel_paused() -> None:
    players = Players(PLAYING)
    bus = Bus(answer=Done(value=None))
    direct = channel_orders(players, bus)
    _ = await direct.run_on_channel(ON_THE_MUSIC)
    players.running = PAUSED
    _ = await direct.run_unnamed(RESUME)
    assert bus.received == [MethodCall(action=PAUSE, values=()), MethodCall(action=PLAY, values=())]


LOUDER_VOICE: Final = OnChannel(intent="speak_louder", channel="voice", slots=())
SOFTER_VOICE: Final = OnChannel(intent="speak_softer", channel="voice", slots=())


def level_orders(levels: Levels, bus: Bus) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(None), tools=TOOLS, bus=bus, players=nothing_runs, channels={}, levels=levels
    )


async def test_an_order_to_speak_louder_makes_its_channel_louder() -> None:
    levels = Levels(moves=True)
    _ = await level_orders(levels, Bus(answer=Done(value=None))).run_on_channel(LOUDER_VOICE)
    assert levels.asked == [("voice", True)]


async def test_an_order_to_speak_softer_makes_its_channel_softer() -> None:
    levels = Levels(moves=True)
    _ = await level_orders(levels, Bus(answer=Done(value=None))).run_on_channel(SOFTER_VOICE)
    assert levels.asked == [("voice", False)]


async def test_an_order_of_level_that_moved_its_channel_has_no_failure() -> None:
    assert await level_orders(Levels(moves=True), Bus(answer=Done(value=None))).run_on_channel(LOUDER_VOICE) is None


async def test_an_order_of_level_at_a_bound_says_that_it_reached_its_limit() -> None:
    direct = level_orders(Levels(moves=False), Bus(answer=Done(value=None)))
    assert await direct.run_on_channel(LOUDER_VOICE) == LimitReached(intent="speak_louder", channel="voice")


async def test_an_order_of_level_reaches_no_tool() -> None:
    bus = Bus(answer=Done(value=None))
    _ = await level_orders(Levels(moves=True), bus).run_on_channel(LOUDER_VOICE)
    assert bus.received == []


async def test_an_order_of_level_that_moved_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await level_orders(Levels(moves=True), Bus(answer=Done(value=None))).run_on_channel(LOUDER_VOICE)
    assert caplog.messages == ["direct order: speak_louder moved the voice channel"]


async def test_an_order_of_level_at_a_bound_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await level_orders(Levels(moves=False), Bus(answer=Done(value=None))).run_on_channel(LOUDER_VOICE)
    assert caplog.messages == ["direct order: speak_louder left the voice channel at its limit"]
