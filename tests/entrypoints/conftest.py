import math
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager, nullcontext, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Final, Protocol, cast

import anyio
import pytest
from aican_acknowledgement.ports import Acknowledgement, Request
from aican_effect.ports import Effect
from aican_encoder.ports import Scores
from aican_kernel.bus import Bus
from aican_kernel.events import Ready
from aican_local_control.choices import KeptOn, TransportChoice
from aican_speech.ports import Cache, Shaping, Synthesis, SynthesisFailed
from aican_telemetry_sink import reports
from aican_tool_call import ports
from aican_transcriber.transcript import Transcript
from aican_transport.audio import RATE
from aican_transport.capabilities import NO_CAPABILITIES, Capabilities
from aican_transport.ports import Outgoing
from aican_transport.received import Received
from anyio.abc import SocketAttribute, SocketStream
from anyio.streams.memory import MemoryObjectReceiveStream, MemoryObjectSendStream

from aican.configuration.language import LanguagePack, language_pack
from aican.configuration.settings import Settings
from aican.entrypoints.control.direct_orders import direct_orders_of
from aican.entrypoints.control.local import Local, ServedOrders
from aican.entrypoints.control.orders import AskedOfTheConversation, no_grammar
from aican.entrypoints.conversation.mouth import base_mouth
from aican.entrypoints.conversation.updates import AssistantSide
from aican.entrypoints.hearing.heard import HearingSide
from aican.entrypoints.hearing.input_processing import Processing, aligning_of
from aican.entrypoints.hearing.listening import HearingPorts
from aican.entrypoints.lifecycle import Draining, Retirements, Switched, Watch, switched
from aican.entrypoints.pipeline import BeforeTheAgent, Kit, Pipeline, SideChannels, Tunable
from aican.entrypoints.recording import UNRECORDED
from aican.entrypoints.running import Running
from aican.entrypoints.side_channels import Recorded, Reporting, RunTold
from aican.entrypoints.speaking.audio_out import AudioOut
from aican.entrypoints.speaking.background import entered_music
from aican.entrypoints.speaking.effects import CLIP, EffectedRecordings, entered_effects
from aican.entrypoints.speaking.mixing import Levels, mix_of
from aican.entrypoints.speaking.speech import Revoicing, Voices
from aican.entrypoints.speaking.text_stages import reply_stages
from aican.entrypoints.speaking.voicing import VOICE, AfterTheAgent, wording_of
from aican.entrypoints.transport import Carrier, Exchange, TransportSwitch
from aican.entrypoints.understanding.routing import route_finder, routes_of
from aican.entrypoints.understanding.text_stages import text_stages
from aican.entrypoints.understanding.understanding import Scoring
from aican.features.control.abilities.recognize_orders.domain.repertoire import Repertoire
from aican.features.control.abilities.take_orders.domain.orders import Terms
from aican.features.control.abilities.take_orders.implementation.take_orders import TakenOrders
from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt, SessionUpdate
from aican.features.conversation.abilities.hold_conversation.implementation.hold_conversation import Mouth
from aican.features.conversation.abilities.hold_conversation.implementation.work_board import WorkBoard
from aican.features.conversation.domain.turn_taking import Event
from aican.features.hearing.abilities.listen.implementation.listen import Tuning
from aican.features.hearing.domain.utterance import Dismissed
from aican.features.speaking.abilities.announce.implementation.announce import Announcements
from aican.features.speaking.abilities.mix.domain.channels import Kind
from aican.features.speaking.abilities.mix.implementation.player import Player
from aican.features.understanding.abilities.understand.implementation.understand import Understanding

DRAINING = Draining(port="a port", after=60.0)
SOUND = b"\x10\x00" * 480


@dataclass(frozen=True, slots=True, kw_only=True)
class Voiced:
    fingerprint: str = "voiced"

    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.speech.voice": self.fingerprint}

    async def whole(self, _sentence: str, /) -> bytes | SynthesisFailed:
        return SOUND

    async def stream(self, _sentence: str, hear: Callable[[bytes], Awaitable[None]], /) -> SynthesisFailed | None:
        await hear(SOUND)
        return None

    def cache(self, _name: str, /) -> Cache:
        return Kept()

    def shaped(self, _shaping: Shaping, /) -> Synthesis:
        return self


VOICED = Voiced()


class Kept:
    async def __call__(self, _sentence: str, /) -> bytes | None:
        return SOUND

    async def stored(self, _sentence: str, /) -> bytes | None:
        return SOUND

    async def prune(self) -> None:
        return None


@dataclass(slots=True, kw_only=True)
class Agent:
    asked: list[str] = field(default_factory=list[str])

    async def prompt(self, prompt: Prompt, /) -> None:
        self.asked.append(prompt.text)

    async def tell(self, text: str, /) -> None:
        self.asked.append(f"told {text}")

    async def cancel(self) -> None:
        self.asked.append("cancelled")

    async def close(self) -> None:
        self.asked.append("closed")

    async def end(self) -> None:
        self.asked.append("ended")


@dataclass(slots=True, kw_only=True)
class Raised:
    up: bool = False

    def hoist(self) -> None:
        self.up = True

    def lower(self) -> bool:
        was, self.up = self.up, False
        return was


@dataclass(slots=True, kw_only=True)
class Acknowledging:
    anticipated: list[Request] = field(default_factory=list[Request])
    already: list[str] = field(default_factory=list[str])

    def anticipate(self, request: Request, /) -> None:
        self.anticipated.append(request)

    def said(self, sentence: str, /) -> None:
        self.already.append(sentence)

    async def __call__(self, _request: Request, /) -> tuple[str, bytes] | None:
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Silences:
    short_pause: float | None = 0.2
    unfinished_silence: float | None = 2.0
    threshold: float | None = 0.6

    @property
    def attributes(self) -> Mapping[str, str | float | bool]:
        return {"aican.turn.detector": "silences"}

    def probability(self, _pcm: bytes, _rate: int, /) -> float:
        return 1.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Loud:
    threshold: float = 0.5

    def probability(self, _pcm: bytes, _rate: int, /) -> float:
        return 1.0


class Words:
    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.transcriber.model": "words"}

    async def recognize(self, pcm: bytes, *, rate: int, language: str) -> Transcript:
        return Transcript(text=f"{len(pcm)} bytes in {language} at {rate}", scores="", confidence=None)


class NoCalls:
    async def call(self, _call: ports.Call, /) -> ports.Outcome:
        return ports.Done(value=None)

    async def presence(self, _actions: tuple[ports.Action, ...], /) -> ports.Presence | ports.Failed:
        return ports.Failed(reason="nothing runs")

    async def taken(self, _name: str, /) -> ports.Outcome:
        return ports.Done(value=None)

    async def open_targets(
        self, _actions: tuple[ports.Action, ...], _targets: tuple[str, ...], /
    ) -> ports.Outcome | ports.NoOpening:
        return ports.NoOpening()


@dataclass(slots=True, kw_only=True)
class Reports:
    kept: list[reports.Report] = field(default_factory=list[reports.Report])

    def __call__(self, report: reports.Report, /) -> None:
        self.kept.append(report)


class NoTransport:
    @property
    def capabilities(self) -> Capabilities:
        return NO_CAPABILITIES

    async def write(self, _text: str, /) -> bool:
        return False

    def discard(self) -> None:
        return None

    async def carry(self, _outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        for each in tuple[Received, ...]():
            yield each


@dataclass(frozen=True, slots=True)
class Presence:
    told: list[bool] = field(default_factory=list[bool])

    def changed(self, *, tells_presence: bool) -> None:
        self.told.append(tells_presence)


def _ready() -> Watch:
    watch = Watch()
    watch.record(ready=True)
    return watch


@dataclass(frozen=True, slots=True)
class Understood:
    routes: tuple[str, ...]

    def __call__(self, words: str, /) -> Sequence[float]:
        return [1.0 if words.strip() == route else 0.0 for route in self.routes]


@dataclass(slots=True, kw_only=True)
class Wired:
    tunable: Tunable
    heard: HearingSide
    agent: Agent
    flag: Raised
    acknowledging: Acknowledging
    reports: Reports
    side: AssistantSide
    updates: MemoryObjectSendStream[SessionUpdate]
    events: MemoryObjectReceiveStream[Event]
    utterances: MemoryObjectReceiveStream[bytes | Dismissed]
    tunings: MemoryObjectReceiveStream[Tuning]
    rebuilds: MemoryObjectReceiveStream[Mouth]
    bus: Bus
    presence: Presence

    @property
    def settings(self) -> Settings:
        return self.tunable.running.settings

    @property
    def pipeline(self) -> Pipeline:
        return self.tunable.kit.pipeline


ANSWER: Final = b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s"


async def _answered(client: SocketStream) -> None:
    async with client:
        with suppress(anyio.EndOfStream, anyio.BrokenResourceError):
            _ = await client.receive()
            await client.send(ANSWER % (len(SOUND), SOUND))


@asynccontextmanager
async def speech_server() -> AsyncGenerator[str]:
    async with await anyio.create_tcp_listener(local_host="127.0.0.1") as listener, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(listener.serve, _answered)
        yield f"http://127.0.0.1:{listener.extra_attributes[SocketAttribute.local_port]()}"
        tasks.cancel_scope.cancel()


class Wire(Protocol):
    def __call__(self, *, engine: Synthesis = VOICED, **sections: object) -> AbstractAsyncContextManager[Wired]: ...


class SettingsOf(Protocol):
    def __call__(self, **sections: object) -> Settings: ...


def taken[T](stream: MemoryObjectReceiveStream[T]) -> list[T]:
    return [stream.receive_nowait() for _ in range(stream.statistics().current_buffer_used)]


def language() -> LanguagePack:
    return language_pack("en")


@pytest.fixture(autouse=True)
def state_of_the_test(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)


def _over(defaults: Mapping[str, object], sections: Mapping[str, object]) -> dict[str, object]:
    return {
        name: {**cast("Mapping[str, object]", default), **cast("Mapping[str, object]", sections[name])}
        for name, default in defaults.items()
        if isinstance(default, Mapping) and isinstance(sections.get(name), Mapping)
    }


@pytest.fixture
def settings_of(tmp_path: Path) -> SettingsOf:
    defaults: dict[str, object] = {
        "language": "en",
        "log_file": str(tmp_path / "aican.log"),
        "transport": {"adapter": "loopback"},
        "hold_music": {"adapter": "none"},
        "speech_synthesis": {"cache_directory": str(tmp_path / "clips")},
        "telemetry": {"opentelemetry": {"directory": str(tmp_path / "telemetry")}},
        "command_sheets": {"directory": str(tmp_path / "sheets")},
    }

    def settings(**sections: object) -> Settings:
        return Settings.model_validate({**defaults, **sections, **_over(defaults, sections)})

    return settings


async def _entered[P](adapters: AsyncExitStack, port: P) -> Switched[P]:
    return await adapters.enter_async_context(switched(nullcontext(port), DRAINING))


def unrung() -> None: ...


async def kept(name: str) -> TransportChoice:
    return KeptOn(transport=name, reason="no transport is chosen in this test")


async def _local(adapters: AsyncExitStack, events: MemoryObjectSendStream[Event]) -> Local:
    def terms() -> Mapping[str, Terms]:
        return {}

    return Local(
        repertoire=Repertoire(tools=(), standards=()),
        control=await _entered(adapters, None),
        watch=await _entered(adapters, None),
        grammar=await adapters.enter_async_context(switched(no_grammar(), DRAINING)),
        calls=await _entered(adapters, NoCalls()),
        orders=ServedOrders(taken=TakenOrders(bridge=AskedOfTheConversation(events=events), terms=terms), choose=kept),
    )


def _before(
    running: Running, local: Local, hearing: HearingPorts, scores: Switched[Scores], said: Switched[Acknowledgement]
) -> BeforeTheAgent:
    orders = direct_orders_of(local, running.settings, Levels(player=None), unrung, running)
    understanding = Understanding(
        scores=Scoring(switch=scores), routes=routes_of(running.settings, language()), written=running.writes_words
    )
    return BeforeTheAgent(
        ports=hearing,
        stages=text_stages(language(), orders),
        orders=orders,
        understanding=understanding,
        scores=scores,
        acknowledging=said,
        route_of=route_finder(understanding),
    )


async def _no_clip(_path: str, _hear: Callable[[bytes], Awaitable[None]], /) -> bool:
    return False


async def _after(adapters: AsyncExitStack, started: Callable[[], Effect], bus: Bus, engine: Synthesis) -> AfterTheAgent:
    voices = Voices(engine)
    announcements = Announcements(wording=wording_of(language()))
    await announcements.recall(engine)
    return AfterTheAgent(
        voices=voices,
        revoicing=Revoicing(voices, await _entered(adapters, engine), partial(bus.publish, Ready(brick=VOICE))),
        announcements=announcements,
        recordings=EffectedRecordings(recordings=_no_clip, started=started),
        stages=reply_stages(language()),
    )


async def _hearing(adapters: AsyncExitStack) -> HearingPorts:
    return HearingPorts(
        detector=await _entered(adapters, Loud()),
        turn=await _entered(adapters, Silences()),
        recognizer=await _entered(adapters, Words()),
    )


def _loudest(summed: bytes, _size: int, /) -> bytes:
    return summed


def _unspoken() -> None:
    return None


def _unworked(_event: Event) -> None:
    return None


@asynccontextmanager
async def _wired(settings: Settings, engine: Synthesis) -> AsyncGenerator[Wired]:
    presence = Presence()
    agent, flag, acknowledging, kept, bus, language_spoken = (
        Agent(),
        Raised(),
        Acknowledging(),
        Reports(),
        Bus(buffer=16),
        language(),
    )
    events_in, events_out = anyio.create_memory_object_stream[Event](math.inf)
    utterances_in, utterances_out = anyio.create_memory_object_stream[bytes | Dismissed](math.inf)
    tunings_in, tunings_out = anyio.create_memory_object_stream[Tuning](math.inf)
    rebuilds_in, rebuilds_out = anyio.create_memory_object_stream[Mouth](math.inf)
    updates_in, updates_out = anyio.create_memory_object_stream[SessionUpdate](math.inf)
    async with (
        events_in,
        events_out,
        utterances_in,
        utterances_out,
        tunings_in,
        tunings_out,
        rebuilds_in,
        rebuilds_out,
        updates_in,
        updates_out,
        AsyncExitStack() as adapters,
    ):
        local = await _local(adapters, events_in)
        effects = await entered_effects(adapters, settings.channels, drain_after=60.0, publish=bus.publish)
        player = Player(clock=anyio.current_time, master=_loudest, mix=mix_of(settings, RATE))
        music = await entered_music(adapters, settings, player.output(Kind.HOLD_MUSIC), effects, bus.publish)
        scores = await _entered(adapters, Understood(tuple(route.name for route in language_spoken.acknowledgements)))
        side = AssistantSide(
            assistant=agent,
            updates=updates_out,
            board=WorkBoard(clock=lambda: datetime(2026, 12, 11, tzinfo=UTC)),
            tool_refusal=flag,
            unanswered_after=30.0,
            attributes={"aican.assistant": "agent"},
            worked=_unworked,
        )
        hearing = await _hearing(adapters)
        running = Running(
            settings=settings,
            told=RunTold(
                hearing=hearing.attributes(),
                speech=engine.attributes,
                assistant=side.attributes,
            ),
            unanswered_after=side.unanswered_after,
        )
        pipeline = Pipeline(
            transport=TransportSwitch(
                transports=await _entered(adapters, NoTransport()),
                carrier=Carrier(settings=settings.transport),
                watch=_ready(),
                changed=presence.changed,
            ),
            exchange=Exchange(),
            audio_in=Processing(await _entered(adapters, None), aligning_of(settings), RATE),
            before_the_agent=_before(
                running,
                local,
                hearing,
                scores,
                await _entered(adapters, acknowledging),
            ),
            agent=side,
            after_the_agent=await _after(adapters, partial(effects.started, CLIP), bus, engine),
            audio_out=AudioOut(
                player=player,
                music=music,
                effects=effects,
                tool_sound=None,
                entries=(),
            ),
            superseded=Retirements(),
        )
        kit = Kit(
            pipeline=pipeline,
            sides=SideChannels(
                bus=bus,
                telemetry=Reporting(switch=await _entered(adapters, kept)),
                recording=Recorded(switch=await _entered(adapters, UNRECORDED)),
                local=local,
                voice_watch=Watch(),
            ),
            language=language_spoken,
        )
        tasks = await adapters.enter_async_context(anyio.create_task_group())
        tunable = Tunable(
            kit=kit,
            running=running,
            tunings=tunings_in,
            events=events_in,
            base=base_mouth(settings, kit, running),
            rebuilds=rebuilds_in,
            tasks=tasks,
        )
        yield Wired(
            tunable=tunable,
            heard=HearingSide(
                events=events_in,
                utterances=utterances_in,
                running=running,
                player=player,
                before=pipeline.before_the_agent,
                language=language_spoken,
                voices=pipeline.after_the_agent.voices,
                spoke=_unspoken,
            ),
            agent=agent,
            flag=flag,
            acknowledging=acknowledging,
            reports=kept,
            side=side,
            updates=updates_in,
            events=events_out,
            utterances=utterances_out,
            tunings=tunings_out,
            rebuilds=rebuilds_out,
            bus=bus,
            presence=presence,
        )


@pytest.fixture
def wire(settings_of: SettingsOf) -> Wire:
    def wired(*, engine: Synthesis = VOICED, **sections: object) -> AbstractAsyncContextManager[Wired]:
        return _wired(settings_of(**sections), engine)

    return wired
