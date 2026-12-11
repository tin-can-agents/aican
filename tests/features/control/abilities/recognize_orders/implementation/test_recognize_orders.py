from dataclasses import dataclass, field, replace
from typing import Final

import pytest

from aican.features.control.abilities.recognize_orders.domain.direct_orders import (
    Intent,
    LimitReached,
    NotAnOrder,
    OnChannel,
    Order,
    Recognition,
    Resume,
    Unnamed,
    Unrunnable,
)
from aican.features.control.abilities.recognize_orders.domain.ports import Grammar
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire, ToolCommands
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.domain.calls import Call
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.running import Running
from tests.features.control.abilities.recognize_orders.domain.test_standards import (
    PLAYER,
    STANDARDS,
    call,
    command,
    order,
    volume,
    volume_read,
)

pytestmark = pytest.mark.anyio

PAUSE: Final = command(f"{PLAYER}.Pause")
PLAY: Final = command(f"{PLAYER}.Play")
MEDIA: Final = "org.example.Media.player"
PAUSED_THERE: Final = call(PAUSE, instance=MEDIA)
PLAYED_THERE: Final = call(PLAY, instance=MEDIA)
TOOLS: Final = Repertoire(
    tools=(ToolCommands(alias="Player", commands=(PAUSE, PLAY, volume(), volume_read()), auto={}, undo={}, orders={}),),
    standards=STANDARDS,
)


@dataclass(frozen=True, slots=True)
class FixedGrammar:
    intent: Intent | None
    sentences: tuple[str, ...] = ()

    def __call__(self, _text: str, /) -> Intent | None:
        return self.intent


@dataclass(slots=True)
class Calls:
    answer: Outcome
    received: list[object] = field(default_factory=list[object])

    async def call(self, call: Call, /) -> Outcome:
        self.received.append(call)
        return self.answer


@dataclass(slots=True)
class Levels:
    moves: bool
    asked: list[tuple[str, bool]] = field(default_factory=list[tuple[str, bool]])

    def __call__(self, channel: str, /, *, louder: bool) -> bool:
        self.asked.append((channel, louder))
        return self.moves


@dataclass(slots=True)
class Conversation:
    resumed: int = 0

    def resume(self) -> None:
        self.resumed += 1


def grammar_of(intent: Intent | None) -> Grammar:
    return FixedGrammar(intent)


def nothing_runs() -> tuple[Running, ...]:
    return ()


def always_written() -> bool:
    return True


def closeness_of_the_settings() -> float:
    return 0.82


def orders(intent: Intent | None, bus: Calls | None = None) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(intent),
        repertoire=TOOLS,
        calls=bus or Calls(answer=Done(value=None)),
        players=nothing_runs,
        channels={},
        levels=Levels(moves=True),
        resuming=Conversation().resume,
        written=always_written,
        closeness=closeness_of_the_settings,
    )


def recognize(text: str, intent: Intent | None) -> Recognition:
    return orders(intent).recognize(text)


PAUSING: Final = order("Player", PAUSE)
LOUDER: Final = replace(order("Player", volume()), call=call(volume(), {"value": 0.5}))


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


RESUMING: Final = Intent(channel=None, name="resume", tool=None, slots=())


def test_as_a_text_stage_an_order_to_resume_is_its_reply() -> None:
    assert orders(RESUMING)("let's resume the conversation") == Resume()


def test_an_order_to_resume_heard_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("let's resume", RESUMING)
    assert 'direct order: "let\'s resume" asks to resume the conversation' in caplog.text


def test_resuming_resumes_the_conversation() -> None:
    conversation = Conversation()
    replace(orders(None), resuming=conversation.resume).resume()
    assert conversation.resumed == 1


def test_resuming_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    orders(None).resume()
    assert "resume order heard: the bridge calls the line again" in caplog.text


def test_as_a_text_stage_words_that_are_no_order_pass_unchanged() -> None:
    assert orders(None)("hello") == "hello"


PAUSE_THE_PLAYER: Final = Intent(channel=None, name="HassMediaPause", tool="Player", slots=())
STOP_THE_PLAYER: Final = Intent(channel=None, name="stop", tool="Player", slots=())


@dataclass(frozen=True, slots=True)
class SpelledGrammar:
    sentences: tuple[str, ...]
    intent: Intent

    def __call__(self, text: str, /) -> Intent | None:
        return self.intent if text in self.sentences else None


def approximating(intent: Intent) -> DirectOrders:
    return replace(orders(None), grammar=SpelledGrammar(sentences=("pose the player",), intent=intent))


def test_words_close_to_a_sentence_of_an_order_are_that_order() -> None:
    assert approximating(PAUSE_THE_PLAYER).recognize("pause the player") == PAUSING


def test_words_close_to_an_order_that_cannot_be_undone_are_no_order() -> None:
    assert approximating(STOP_THE_PLAYER).recognize("pause the player") == NotAnOrder()


def test_words_far_from_every_sentence_are_no_order() -> None:
    assert approximating(PAUSE_THE_PLAYER).recognize("play the piano") == NotAnOrder()


def test_words_below_the_closeness_of_the_settings_are_no_order() -> None:
    assert replace(approximating(PAUSE_THE_PLAYER), closeness=lambda: 0.95).recognize("pause the player") == (
        NotAnOrder()
    )


def test_an_order_recognised_by_approximation_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = approximating(PAUSE_THE_PLAYER).recognize("pause the player")
    assert caplog.messages == [
        "direct order: 'pause the player' recognised by approximation as 'pose the player' (score 0.89)",
        f"direct order: 'pause the player' is {PLAYER}.Pause of Player",
    ]


def test_an_order_recognised_by_approximation_while_nothing_is_written_is_not_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    _ = replace(approximating(PAUSE_THE_PLAYER), written=never_written).recognize("pause the player")
    assert caplog.messages == []


UNRUNNABLE_LOG: Final = (
    "direct order: 'next on the player' asks HassMediaNext of Player, which cannot run: "
    f"Player has no accepted command {PLAYER}.Next"
)


def test_a_recognised_order_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("Player pause", None)
    assert caplog.messages == [f"direct order: 'Player pause' is {PLAYER}.Pause of Player"]


def never_written() -> bool:
    return False


@pytest.mark.parametrize("intent", [None, RESUMING, Intent(channel=None, name="HassMediaPause", tool=None, slots=())])
def test_an_order_said_while_nothing_is_written_is_not_logged(
    caplog: pytest.LogCaptureFixture, intent: Intent | None
) -> None:
    caplog.set_level("INFO")
    _ = replace(orders(intent), written=never_written).recognize("Player pause")
    assert caplog.messages == []


def test_an_order_that_cannot_run_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("next on the player", Intent(channel=None, name="HassMediaNext", tool="Player", slots=()))
    assert caplog.messages == [UNRUNNABLE_LOG]


async def test_an_order_is_called() -> None:
    bus = Calls(answer=Done(value=None))
    _ = await orders(None, bus).run(PAUSING)
    assert bus.received == [PAUSING.call]


async def test_an_order_with_a_level_is_called_with_it() -> None:
    bus = Calls(answer=Done(value=None))
    _ = await orders(None, bus).run(LOUDER)
    assert bus.received == [LOUDER.call]


async def test_the_outcome_of_the_call_is_returned() -> None:
    assert await orders(None, Calls(answer=Failed(reason="not running"))).run(PAUSING) == Failed(reason="not running")


PLAYING: Final = (Running(alias="Player", name="org.example.Media.player", active=True, rank=None, main=True),)
PAUSED: Final = (Running(alias="Player", name="org.example.Media.player", active=False, rank=None, main=True),)
PAUSE_ALL: Final = Unnamed(intent="HassMediaPause", slots=())
RESUME: Final = Unnamed(intent="HassMediaUnpause", slots=())
NEXT: Final = Unnamed(intent="HassMediaNext", slots=())


@dataclass(slots=True)
class Players:
    running: tuple[Running, ...]

    def __call__(self) -> tuple[Running, ...]:
        return self.running


def unnamed_orders(players: Players, bus: Calls) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(None),
        repertoire=TOOLS,
        calls=bus,
        players=players,
        channels={},
        levels=Levels(moves=True),
        resuming=Conversation().resume,
        written=always_written,
        closeness=closeness_of_the_settings,
    )


async def paused_then_resumed(answer: Outcome) -> list[object]:
    players = Players(PLAYING)
    bus = Calls(answer=answer)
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
    bus = Calls(answer=Done(value=None))
    _ = await unnamed_orders(Players(PLAYING), bus).run_unnamed(PAUSE_ALL)
    assert bus.received == [PAUSED_THERE]


async def test_an_unnamed_order_that_runs_has_no_failure() -> None:
    assert await unnamed_orders(Players(PLAYING), Calls(answer=Done(value=None))).run_unnamed(PAUSE_ALL) is None


async def test_a_resume_runs_on_what_the_bridge_paused() -> None:
    assert await paused_then_resumed(Done(value=None)) == [
        PAUSED_THERE,
        PLAYED_THERE,
    ]


async def test_a_pause_that_failed_is_not_resumed() -> None:
    assert await paused_then_resumed(Failed(reason="refused")) == [PAUSED_THERE]


PLAYING_BY_NAME: Final = order("Player", PLAY)


async def paused_by_name_then_resumed(answer: Outcome) -> list[object]:
    players = Players(PLAYING)
    bus = Calls(answer=answer)
    direct = unnamed_orders(players, bus)
    _ = await direct.run_named(PAUSING)
    players.running = PAUSED
    _ = await direct.run_unnamed(RESUME)
    return bus.received


async def test_a_resume_runs_on_what_the_bridge_paused_by_name() -> None:
    assert await paused_by_name_then_resumed(Done(value=None)) == [
        PAUSING.call,
        PLAYED_THERE,
    ]


async def test_a_pause_by_name_that_failed_is_not_resumed() -> None:
    assert await paused_by_name_then_resumed(Failed(reason="refused")) == [PAUSING.call]


async def test_a_resume_leaves_what_the_bridge_played_by_name() -> None:
    players = Players(PLAYING)
    direct = unnamed_orders(players, Calls(answer=Done(value=None)))
    _ = await direct.run_unnamed(PAUSE_ALL)
    players.running = PAUSED
    _ = await direct.run_named(PLAYING_BY_NAME)
    assert await direct.run_unnamed(RESUME) == "the bridge paused no tool that is still paused"


async def test_the_outcome_of_a_named_order_is_returned() -> None:
    direct = unnamed_orders(Players(PLAYING), Calls(answer=Failed(reason="not running")))
    assert await direct.run_named(PAUSING) == Failed(reason="not running")


async def test_an_unnamed_order_that_reaches_no_tool_says_why() -> None:
    bus = Calls(answer=Done(value=None))
    assert await unnamed_orders(Players(PAUSED), bus).run_unnamed(PAUSE_ALL) == "no tool is active"


async def test_an_unnamed_order_that_fails_says_on_which_tool() -> None:
    bus = Calls(answer=Failed(reason="refused"))
    assert await unnamed_orders(Players(PLAYING), bus).run_unnamed(PAUSE_ALL) == "Player: refused"


async def test_an_unnamed_order_a_tool_cannot_run_says_why() -> None:
    bus = Calls(answer=Done(value=None))
    assert await unnamed_orders(Players(PLAYING), bus).run_unnamed(NEXT) == (
        f"Player: Player has no accepted command {PLAYER}.Next"
    )


ON_THE_CHANNEL: Final = frozenset({"Player"})
ELSEWHERE: Final = frozenset({"Clock"})


async def hushed_then_heard(players: Players, bus: Calls, aliases: frozenset[str]) -> list[object]:
    direct = unnamed_orders(players, bus)
    await direct.hush(aliases, hushed=True)
    players.running = PAUSED
    await direct.hush(aliases, hushed=False)
    return bus.received


async def test_a_hushed_channel_pauses_its_tools_that_play() -> None:
    bus = Calls(answer=Done(value=None))
    await unnamed_orders(Players(PLAYING), bus).hush(ON_THE_CHANNEL, hushed=True)
    assert bus.received == [PAUSED_THERE]


async def test_a_hushed_channel_pauses_a_tool_that_the_bridge_may_not_resume() -> None:
    bus = Calls(answer=Done(value=None))
    direct = unnamed_orders(Players(PLAYING), bus)
    tool = replace(TOOLS.tools[0], auto={PLAY.name: False})
    await replace(direct, repertoire=replace(TOOLS, tools=(tool,))).hush(ON_THE_CHANNEL, hushed=True)
    assert bus.received == [PAUSED_THERE]


async def test_a_hushed_channel_leaves_the_tools_of_other_channels_alone() -> None:
    bus = Calls(answer=Done(value=None))
    await unnamed_orders(Players(PLAYING), bus).hush(ELSEWHERE, hushed=True)
    assert bus.received == []


async def test_a_channel_heard_again_resumes_what_its_hush_paused() -> None:
    assert await hushed_then_heard(Players(PLAYING), Calls(answer=Done(value=None)), ON_THE_CHANNEL) == [
        PAUSED_THERE,
        PLAYED_THERE,
    ]


async def test_a_channel_heard_again_leaves_a_tool_paused_by_a_voice_order() -> None:
    players = Players(PLAYING)
    bus = Calls(answer=Done(value=None))
    direct = unnamed_orders(players, bus)
    _ = await direct.run_unnamed(PAUSE_ALL)
    players.running = PAUSED
    await direct.hush(ON_THE_CHANNEL, hushed=False)
    assert bus.received == [PAUSED_THERE]


async def test_a_voice_resume_leaves_a_tool_paused_by_a_hush() -> None:
    players = Players(PLAYING)
    direct = unnamed_orders(players, Calls(answer=Done(value=None)))
    await direct.hush(ON_THE_CHANNEL, hushed=True)
    players.running = PAUSED
    assert await direct.run_unnamed(RESUME) == "the bridge paused no tool that is still paused"


async def test_a_hush_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await unnamed_orders(Players(PLAYING), Calls(answer=Done(value=None))).hush(ON_THE_CHANNEL, hushed=True)
    assert caplog.messages[-1] == "hushed channel: HassMediaPause reached org.example.Media.player"


async def test_a_hush_that_reaches_no_tool_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await unnamed_orders(Players(PAUSED), Calls(answer=Done(value=None))).hush(ON_THE_CHANNEL, hushed=True)
    assert caplog.messages[-1] == "hushed channel: HassMediaPause reaches no tool: no tool is active"


async def test_a_hush_that_fails_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    await unnamed_orders(Players(PLAYING), Calls(answer=Failed(reason="refused"))).hush(ON_THE_CHANNEL, hushed=True)
    assert caplog.messages[-1] == "hushed channel: HassMediaPause failed: Player: refused"


ON_THE_MUSIC: Final = OnChannel(intent="HassMediaPause", channel="programs", slots=())
CHANNELS: Final = {"programs": frozenset({"Player"})}


def channel_orders(players: Players, bus: Calls) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(None),
        repertoire=TOOLS,
        calls=bus,
        players=players,
        channels=CHANNELS,
        levels=Levels(moves=True),
        resuming=Conversation().resume,
        written=always_written,
        closeness=closeness_of_the_settings,
    )


def test_as_a_text_stage_an_order_aimed_at_a_channel_is_its_reply() -> None:
    heard = Intent(name="HassMediaPause", tool=None, channel="programs", slots=())
    assert orders(heard)("pause the music") == ON_THE_MUSIC


def test_an_order_aimed_at_a_channel_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = recognize("pause the music", Intent(name="HassMediaPause", tool=None, channel="programs", slots=()))
    assert caplog.messages == ["direct order: 'pause the music' is HassMediaPause aimed at the programs channel"]


async def test_an_order_aimed_at_a_channel_runs_on_its_tools_that_play() -> None:
    bus = Calls(answer=Done(value=None))
    assert await channel_orders(Players(PLAYING), bus).run_on_channel(ON_THE_MUSIC) is None
    assert bus.received == [PAUSED_THERE]


async def test_an_order_aimed_at_a_channel_without_tools_says_why() -> None:
    alarm = OnChannel(intent="stop", channel="alarm", slots=())
    bus = Calls(answer=Done(value=None))
    assert await channel_orders(Players(PLAYING), bus).run_on_channel(alarm) == (
        "no tool is declared on the alarm channel"
    )


async def test_a_voice_resume_resumes_what_an_order_aimed_at_a_channel_paused() -> None:
    players = Players(PLAYING)
    bus = Calls(answer=Done(value=None))
    direct = channel_orders(players, bus)
    _ = await direct.run_on_channel(ON_THE_MUSIC)
    players.running = PAUSED
    _ = await direct.run_unnamed(RESUME)
    assert bus.received == [PAUSED_THERE, PLAYED_THERE]


LOUDER_VOICE: Final = OnChannel(intent="speak_louder", channel="voice", slots=())
SOFTER_VOICE: Final = OnChannel(intent="speak_softer", channel="voice", slots=())


def level_orders(levels: Levels, bus: Calls) -> DirectOrders:
    return DirectOrders(
        grammar=grammar_of(None),
        repertoire=TOOLS,
        calls=bus,
        players=nothing_runs,
        channels={},
        levels=levels,
        resuming=Conversation().resume,
        written=always_written,
        closeness=closeness_of_the_settings,
    )


async def test_an_order_to_speak_louder_makes_its_channel_louder() -> None:
    levels = Levels(moves=True)
    _ = await level_orders(levels, Calls(answer=Done(value=None))).run_on_channel(LOUDER_VOICE)
    assert levels.asked == [("voice", True)]


async def test_an_order_to_speak_softer_makes_its_channel_softer() -> None:
    levels = Levels(moves=True)
    _ = await level_orders(levels, Calls(answer=Done(value=None))).run_on_channel(SOFTER_VOICE)
    assert levels.asked == [("voice", False)]


async def test_an_order_of_level_that_moved_its_channel_has_no_failure() -> None:
    assert await level_orders(Levels(moves=True), Calls(answer=Done(value=None))).run_on_channel(LOUDER_VOICE) is None


async def test_an_order_of_level_at_a_bound_says_that_it_reached_its_limit() -> None:
    direct = level_orders(Levels(moves=False), Calls(answer=Done(value=None)))
    assert await direct.run_on_channel(LOUDER_VOICE) == LimitReached(intent="speak_louder", channel="voice")


async def test_an_order_of_level_reaches_no_tool() -> None:
    bus = Calls(answer=Done(value=None))
    _ = await level_orders(Levels(moves=True), bus).run_on_channel(LOUDER_VOICE)
    assert bus.received == []


async def test_an_order_of_level_that_moved_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await level_orders(Levels(moves=True), Calls(answer=Done(value=None))).run_on_channel(LOUDER_VOICE)
    assert caplog.messages == ["direct order: speak_louder moved the voice channel"]


async def test_an_order_of_level_at_a_bound_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await level_orders(Levels(moves=False), Calls(answer=Done(value=None))).run_on_channel(LOUDER_VOICE)
    assert caplog.messages == ["direct order: speak_louder left the voice channel at its limit"]


def set_to(value: float) -> Call:
    return call(volume(), {"value": value})


@pytest.mark.parametrize(
    ("order", "answer", "undoing"),
    [
        (PAUSING, Done(value=None), call(PLAY)),
        (LOUDER, Done(value=0.2), set_to(0.2)),
        (LOUDER, Failed(reason="no such property"), None),
        (replace(PAUSING, undo=None), Done(value=None), None),
    ],
)
async def test_what_undoes_an_order_is_known_before_it_runs(
    order: Order, answer: Outcome, undoing: Call | None
) -> None:
    assert await orders(None, Calls(answer=answer)).undoing(order) == undoing


async def test_the_value_to_restore_is_read_from_the_tool() -> None:
    bus = Calls(answer=Done(value=0.2))
    _ = await orders(None, bus).undoing(LOUDER)
    assert bus.received == [call(volume_read())]
