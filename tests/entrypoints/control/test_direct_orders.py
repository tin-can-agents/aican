import logging
from dataclasses import dataclass, replace
from typing import Final

import pytest

from aican.configuration.settings import GrammarSettings, Settings, ToolCallsSettings
from aican.entrypoints.control.direct_orders import GrammarCloseness, RunningOrders, direct_orders_of
from aican.entrypoints.control.orders import standards_of
from aican.entrypoints.control.tool_calls import tool_calls_of
from aican.entrypoints.control.tools import STATE_FILE, declared_tools
from aican.entrypoints.speaking.mixing import Levels
from aican.features.control.abilities.authorize_tools.domain.authorization import acceptance
from aican.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from aican.features.control.abilities.recognize_orders.domain.direct_orders import Intent
from aican.features.control.abilities.recognize_orders.domain.repertoire import Command, Repertoire, ToolCommands
from aican.features.control.abilities.recognize_orders.implementation.recognize_orders import DirectOrders
from aican.features.control.domain.calls import Call
from aican.features.control.domain.ports import Done, Failed, Outcome
from aican.features.control.domain.running import Running
from aican.features.conversation.domain.turn_taking import OrderDone
from tests.entrypoints.conftest import SettingsOf, Wire

pytestmark = pytest.mark.anyio

PLAYER: Final = "org.mpris.MediaPlayer2.Player"
STANDARDS: Final = standards_of(tool_calls_of(ToolCallsSettings()).values())
WIRED: Final = ToolCommands(
    alias="player",
    commands=tuple(
        Command(name=f"{PLAYER}.{name}", title=name, action={"member": name}, parameters={}, orderable=True)
        for name in ("Pause", "Play", "Next")
    ),
    auto={},
    undo={},
    orders={},
)
NEXT_OF_THE_PLAYER: Final = Intent(name="HassMediaNext", tool="player", channel=None, slots=())
PAUSE: Final = Intent(name="HassMediaPause", tool=None, channel=None, slots=())
PAUSE_OF_THE_MUSIC: Final = Intent(name="HassMediaPause", tool=None, channel="programs", slots=())
PAUSE_OF_A_GHOST: Final = Intent(name="HassMediaPause", tool="ghost", channel=None, slots=())
DONE: Final = Done(value=None)
LOUDER: Final = Intent(name="speak_louder", tool=None, channel=None, slots=())
RESUMING: Final = Intent(name="resume", tool=None, channel=None, slots=())


@dataclass(slots=True, kw_only=True)
class Carried:
    outcome: Outcome

    async def call(self, _call: Call, /) -> Outcome:
        return self.outcome


@dataclass(slots=True, kw_only=True)
class Conversation:
    resumed: int = 0

    def resume(self) -> None:
        self.resumed += 1


@dataclass(frozen=True, slots=True)
class FixedGrammar:
    intent: Intent | None
    sentences: tuple[str, ...] = ()

    def __call__(self, _text: str, /) -> Intent | None:
        return self.intent


def always_written() -> bool:
    return True


def always_exact() -> float:
    return 1.0


async def ran(
    intent: Intent | None, *, outcome: Outcome = DONE, moves: bool = True, conversation: Conversation | None = None
) -> OrderDone | str:
    def players() -> tuple[Running, ...]:
        return (Running(alias="player", name="the player", active=True, rank=0, main=True),)

    def levels(_channel: str, /, *, louder: bool) -> bool:
        return moves and louder

    direct = DirectOrders(
        grammar=FixedGrammar(intent),
        repertoire=Repertoire(tools=(WIRED,), standards=STANDARDS),
        calls=Carried(outcome=outcome),
        players=players,
        channels={"programs": frozenset({"player"})},
        levels=levels,
        resuming=(conversation or Conversation()).resume,
        written=always_written,
        closeness=always_exact,
    )
    return await RunningOrders(direct=direct).run("do it")


@pytest.mark.parametrize(
    ("intent", "done"),
    [
        (NEXT_OF_THE_PLAYER, OrderDone(order="HassMediaNext", channel=None, at_limit=False)),
        (PAUSE, OrderDone(order="HassMediaPause", channel=None, at_limit=False)),
        (PAUSE_OF_THE_MUSIC, OrderDone(order="HassMediaPause", channel="programs", at_limit=False)),
        (LOUDER, OrderDone(order="speak_louder", channel="voice", at_limit=False)),
        (RESUMING, OrderDone(order="resume", channel=None, at_limit=False)),
        (PAUSE_OF_A_GHOST, "no tool is named ghost"),
        (None, "the words are no longer an order the bridge recognises"),
    ],
)
async def test_an_order_run_tells_what_was_done(intent: Intent | None, done: OrderDone | str) -> None:
    assert await ran(intent) == done


@pytest.mark.parametrize(
    ("intent", "reason"),
    [
        (NEXT_OF_THE_PLAYER, "it hung"),
        (PAUSE, "player: it hung"),
        (PAUSE_OF_THE_MUSIC, "player: it hung"),
    ],
)
async def test_an_order_that_fails_tells_why(intent: Intent, reason: str) -> None:
    assert await ran(intent, outcome=Failed(reason="it hung")) == reason


async def test_an_order_to_resume_resumes_the_conversation() -> None:
    conversation = Conversation()
    _ = await ran(RESUMING, conversation=conversation)
    assert conversation.resumed == 1


async def test_a_channel_at_its_limit_is_told() -> None:
    assert await ran(LOUDER, moves=False) == OrderDone(order="speak_louder", channel="voice", at_limit=True)


def shelved(settings: Settings) -> Settings:
    directory = settings.command_sheets.directory
    directory.mkdir(parents=True, exist_ok=True)
    accepted, _ = declared_tools(settings)
    LedgerFile(directory / STATE_FILE).save({accepted.alias: acceptance(accepted, None, ())})
    _ = (directory / f"{accepted.alias}.json").write_text('{"tools": []}', encoding="utf-8")
    return settings


async def test_the_orders_of_the_tools_are_reported_at_the_start(
    wire: Wire, settings_of: SettingsOf, caplog: pytest.LogCaptureFixture
) -> None:
    settings = shelved(settings_of(tools=[{"alias": "player", "command": "a"}, {"alias": "radio", "command": "b"}]))
    async with wire() as wired:
        local = wired.tunable.kit.sides.local
        tools = tuple(
            ToolCommands(alias=alias, commands=(), auto={}, undo={}, orders={}) for alias in ("player", "radio")
        )
        served = replace(local, repertoire=Repertoire(tools=tools, standards=()))
        caplog.clear()
        with caplog.at_level(logging.INFO):
            _ = direct_orders_of(served, settings, Levels(player=None), Conversation().resume, wired.tunable.running)
    assert [" ".join(message.split()[:4]) for message in caplog.messages] == [
        "direct orders: 2 tools",
        "direct orders: player serves",
        "the sheet of player",
    ]


async def test_the_direct_orders_resume_the_conversation_through_what_the_bridge_gives_them(
    wire: Wire, settings_of: SettingsOf
) -> None:
    conversation = Conversation()
    async with wire() as wired:
        local = wired.tunable.kit.sides.local
        direct_orders_of(local, settings_of(), Levels(player=None), conversation.resume, wired.tunable.running).resume()
    assert conversation.resumed == 1


async def test_the_closeness_of_an_order_follows_the_settings_reloaded(wire: Wire, settings_of: SettingsOf) -> None:
    async with wire() as wired:
        running = wired.tunable.running
        running.settings = settings_of(grammar={"closeness": 0.9})
        closeness = GrammarCloseness(running)()
    assert closeness == 0.9


def test_the_closeness_of_an_order_is_0_82_by_default() -> None:
    assert GrammarSettings().closeness == 0.82
