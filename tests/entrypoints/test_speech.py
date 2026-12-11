from collections import defaultdict
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from typing import Final, override

import anyio
import pytest
from aican_acknowledgement.ports import Voice
from aican_kernel.adapter import Context, Publish, Schema, Section
from aican_kernel.discovery import Unfit, Unknown
from aican_kernel.events import Event, Failed, Ready, Starting, Stopped
from aican_kernel.problems import Category, Problem
from aican_speech.ports import Cache, Shaping, SpeechAdapter, Synthesis, SynthesisFailed

from aican.configuration.language import language_pack
from aican.configuration.settings import Settings, SpeechSynthesisSettings
from aican.entrypoints import speech
from aican.entrypoints.lifecycle import Draining, Refusal, Retirements, switched
from aican.entrypoints.speech import (
    SPEECH_SYNTHESIS,
    Revoicing,
    Voices,
    adapter_of,
    opened_speech,
    section_of,
    voice_of,
    voice_streamed,
)

SAMPLES = b"\x10\x00\xf0\xff"


@dataclass(frozen=True)
class Voiced:
    fingerprint: str = "voiced"

    async def whole(self, _sentence: str) -> bytes | SynthesisFailed:
        return SAMPLES

    async def stream(self, _sentence: str, hear: Callable[[bytes], Awaitable[None]]) -> SynthesisFailed | None:
        await hear(SAMPLES)
        return None

    @property
    def attributes(self) -> Mapping[str, str]:
        return {}

    def cache(self, _name: str, /) -> Cache:
        raise NotImplementedError

    def shaped(self, _shaping: Shaping, /) -> Synthesis:
        return self


@dataclass(frozen=True)
class Reshaped(Voiced):
    shaping: str = ""

    @override
    def shaped(self, shaping: Shaping, /) -> Synthesis:
        return Reshaped(shaping=shaping.fingerprint)


@dataclass(frozen=True)
class Voiceless:
    fingerprint: str = "voiceless"

    async def whole(self, sentence: str) -> bytes | SynthesisFailed:
        return SynthesisFailed(sentence=sentence, reason="ConnectError: All connection attempts failed")

    async def stream(self, sentence: str, _hear: Callable[[bytes], Awaitable[None]]) -> SynthesisFailed | None:
        return SynthesisFailed(sentence=sentence, reason="ConnectError: All connection attempts failed")

    @property
    def attributes(self) -> Mapping[str, str]:
        return {}

    def cache(self, _name: str, /) -> Cache:
        raise NotImplementedError

    def shaped(self, _shaping: Shaping, /) -> Synthesis:
        return self


@dataclass
class Ear:
    heard: list[bytes] = field(default_factory=list)

    async def __call__(self, pcm: bytes) -> None:
        self.heard.append(pcm)


async def ignored(_pcm: bytes) -> None:
    pass


@pytest.mark.anyio
async def test_a_sentence_gets_the_whole_voice_of_the_synthesis() -> None:
    assert await voice_of(Voiced(), "Hello.") == SAMPLES


@pytest.mark.anyio
async def test_a_sentence_without_voice_is_skipped() -> None:
    assert await voice_of(Voiceless(), "Hello.") is None


@pytest.mark.anyio
async def test_a_streamed_sentence_is_heard_as_the_synthesis_streams_it() -> None:
    ear = Ear()
    _ = await voice_streamed(Voiced(), "Hello.", ear)
    assert ear.heard == [SAMPLES]


@pytest.mark.anyio
async def test_a_streamed_sentence_without_voice_tells_its_voice_failed() -> None:
    assert not await voice_streamed(Voiceless(), "Hello.", ignored)


@pytest.mark.anyio
async def test_a_streamed_sentence_without_voice_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    _ = await voice_streamed(Voiceless(), "Hello.", ignored)
    assert "no voice for 'Hello.': ConnectError: All connection attempts failed" in caplog.text


@pytest.mark.anyio
async def test_a_sentence_without_voice_is_logged_with_its_error(caplog: pytest.LogCaptureFixture) -> None:
    _ = await voice_of(Voiceless(), "Hello.")
    assert "no voice for 'Hello.': ConnectError: All connection attempts failed" in caplog.text


@pytest.mark.anyio
async def test_a_streamed_sentence_tells_its_voice_came_whole() -> None:
    assert await voice_streamed(Voiced(), "Hello.", ignored)


MUMBLE = {
    "adapter": "loopback",
}


FRENCH = language_pack("fr")
PROMPTLY = 1.0
DRAINING = Draining(port="speech_synthesis", after=60.0)


def settings_of(synthesis: dict[str, object] | None = None, channels: dict[str, object] | None = None) -> Settings:
    return Settings.model_validate(
        {
            "transport": MUMBLE,
            "speech_synthesis": synthesis or {},
            "channels": channels or {},
        }
    )


class Told(list[Event]):
    async def __call__(self, event: Event, /) -> None:
        self.append(event)


class Opened:
    @property
    def schema(self) -> Schema:
        return {}

    def available(self) -> bool:
        return True

    def problems(self, _section: Section, /) -> list[Problem]:
        return []

    def __init__(self) -> None:
        self.sections: list[Section] = []
        self.bricks: list[str] = []

    @asynccontextmanager
    async def opened(self, section: Section, context: Context, /) -> AsyncGenerator[Synthesis]:
        self.sections.append(section)
        self.bricks.append(context.brick)
        yield Reshaped()


def installed(monkeypatch: pytest.MonkeyPatch, adapter: SpeechAdapter | Unfit | Unknown) -> None:
    def found(_name: str, /) -> SpeechAdapter | Unknown | Unfit:
        return adapter

    monkeypatch.setattr(speech, "speech_adapter", found)


def test_an_adapter_nobody_installs_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch, Unknown(name="openai", known=()))
    with pytest.raises(LookupError, match="openai"):
        _ = adapter_of(settings_of())


def test_an_entry_point_that_does_not_build_an_adapter_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch, Unfit(name="openai", value="somewhere:Anything"))
    with pytest.raises(LookupError, match="openai"):
        _ = adapter_of(settings_of())


def test_the_adapter_chosen_by_the_settings_is_the_one_found(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = Opened()
    installed(monkeypatch, adapter)
    assert adapter_of(settings_of()) is adapter


def test_the_section_handed_over_holds_the_table_of_the_adapter_the_shared_keys_and_the_voice_of_the_language() -> None:
    settings = settings_of(
        {"gain": 1.5, "cache_directory": "/var/cache/aican", "openai": {"model": "other"}},
    )
    section = section_of(settings, FRENCH)
    assert (section["model"], section["gain"], section["cache_directory"], section["language_voice"]) == (
        "other",
        1.5,
        "/var/cache/aican",
        FRENCH.voice,
    )


def test_the_table_of_another_adapter_is_not_handed_over() -> None:
    settings = SpeechSynthesisSettings.model_validate({"openai": {"model": "a"}, "other": {"model": "b"}})
    assert (
        section_of(Settings.model_validate({"transport": MUMBLE, "speech_synthesis": settings}), FRENCH)["model"] == "a"
    )


@pytest.mark.anyio
async def test_the_adapter_is_opened_with_its_brick_and_its_section_and_the_core_says_it_starts_and_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter = Opened()
    installed(monkeypatch, adapter)
    told = Told()
    async with opened_speech(settings_of(), FRENCH, told) as synthesis:
        assert isinstance(synthesis, Voiced)
    assert (adapter.bricks, [type(event) for event in told]) == ([SPEECH_SYNTHESIS], [Starting, Stopped])


FASTER: Final[dict[str, object]] = {
    "voice": {"effects": {"ffmpeg": {"chain": [{"effect": "speed", "factor": 1.2}]}}},
}


@pytest.mark.anyio
async def test_the_voice_opened_goes_through_the_effects_of_its_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    installed(monkeypatch, Opened())
    async with opened_speech(settings_of(channels=FASTER), FRENCH, Told()) as synthesis:
        assert synthesis == Reshaped(shaping="atempo=1.2")


pytestmark = pytest.mark.anyio


SOUND: Final = b"\x01\x00"


@dataclass(frozen=True, slots=True)
class Engine:
    fingerprint: str

    @property
    def attributes(self) -> Mapping[str, str]:
        return {}

    async def whole(self, _sentence: str, /) -> bytes | SynthesisFailed:
        return SOUND

    async def stream(self, _sentence: str, _hear: Callable[[bytes], Awaitable[None]], /) -> SynthesisFailed | None:
        return None

    def cache(self, _name: str, /) -> Cache:
        raise NotImplementedError

    def shaped(self, _shaping: Shaping, /) -> Synthesis:
        return self


@dataclass(slots=True)
class Follower:
    prepared: list[tuple[str, str]] = field(default_factory=list)

    async def __call__(self, voice: Voice, /, *, live: str) -> None:
        self.prepared.append((voice.fingerprint, live))


def ready(engine: Engine) -> Voices:
    voices = Voices(engine)
    voices.ready = True
    return voices


async def test_a_sentence_is_voiced_by_the_live_voice() -> None:
    assert await Voices(Engine("first")).whole("Hello.") == SOUND


async def test_a_follower_joining_before_the_voice_is_ready_prepares_nothing() -> None:
    follower = Follower()
    async with Voices(Engine("first")).following(follower):
        assert follower.prepared == []


async def test_a_follower_joining_a_ready_voice_prepares_it_at_once() -> None:
    follower = Follower()
    async with ready(Engine("first")).following(follower):
        assert follower.prepared == [("first", "first")]


async def test_a_follower_joining_while_a_voice_is_coming_prepares_both() -> None:
    voices = ready(Engine("first"))
    voices.target = Engine("second")
    follower = Follower()
    async with voices.following(follower):
        assert follower.prepared == [("first", "first"), ("second", "first")]


async def test_every_follower_prepares_a_coming_voice() -> None:
    voices = Voices(Engine("first"))
    one, other = Follower(), Follower()
    async with voices.following(one), voices.following(other):
        await voices.prepare(Engine("second"))
    assert (one.prepared, other.prepared) == ([("second", "first")], [("second", "first")])


async def test_a_follower_gone_prepares_no_more() -> None:
    voices = Voices(Engine("first"))
    follower = Follower()
    async with voices.following(follower):
        pass
    await voices.prepare(Engine("second"))
    assert follower.prepared == []


async def test_a_voice_said_ready_again_is_prepared_again() -> None:
    voices = ready(Engine("first"))
    follower = Follower()
    async with voices.following(follower):
        await voices.refresh()
    assert follower.prepared == [("first", "first"), ("first", "first")]


async def test_nothing_is_prepared_when_a_voice_is_said_ready_before_the_greeting() -> None:
    voices = Voices(Engine("first"))
    follower = Follower()
    async with voices.following(follower):
        await voices.refresh()
    assert follower.prepared == []


@dataclass(slots=True)
class Engines:
    closed: list[str] = field(default_factory=list)
    gone: defaultdict[str, anyio.Event] = field(default_factory=lambda: defaultdict(anyio.Event))

    def opened(self, fingerprint: str) -> Callable[[Publish], AbstractAsyncContextManager[Synthesis]]:
        return partial(self._opened, fingerprint)

    @asynccontextmanager
    async def _opened(self, fingerprint: str, publish: Publish) -> AsyncGenerator[Synthesis]:
        await publish(Ready(brick=SPEECH_SYNTHESIS))
        try:
            yield Engine(fingerprint)
        finally:
            self.closed.append(fingerprint)
            self.gone[fingerprint].set()

    async def left(self, fingerprint: str) -> None:
        with anyio.fail_after(PROMPTLY):
            await self.gone[fingerprint].wait()


@asynccontextmanager
async def mute(_publish: Publish) -> AsyncGenerator[Synthesis]:
    await _publish(
        Failed(brick=SPEECH_SYNTHESIS, problem=Problem(category=Category.RECOVERING, message="no voice", detail="x"))
    )
    yield Engine("mute")


@dataclass(slots=True)
class Rebuilds:
    told: anyio.Event = field(default_factory=anyio.Event)

    async def __call__(self) -> None:
        self.told.set()


@dataclass(frozen=True, slots=True)
class StuckOn:
    fingerprint: str
    reached: anyio.Event = field(default_factory=anyio.Event)

    async def __call__(self, voice: Voice, /, *, live: str) -> None:
        if voice.fingerprint == self.fingerprint != live:
            self.reached.set()
            await anyio.sleep_forever()


@dataclass(frozen=True, slots=True, kw_only=True)
class Revoiced:
    engines: Engines
    superseded: Retirements
    rebuilds: Rebuilds
    revoicing: Revoicing
    published: Told


@asynccontextmanager
async def revoicing_from(first: str) -> AsyncGenerator[tuple[Revoiced, anyio.abc.TaskGroup]]:
    engines, superseded, rebuilds, published = Engines(), Retirements(), Rebuilds(), Told()
    async with switched(engines.opened(first)(published), DRAINING) as voice, anyio.create_task_group() as tasks:
        _ = superseded.held(voice)
        revoicing = Revoicing(ready(Engine(first)), voice, rebuilds)
        yield (
            Revoiced(
                engines=engines, superseded=superseded, rebuilds=rebuilds, revoicing=revoicing, published=published
            ),
            tasks,
        )
        tasks.cancel_scope.cancel()


async def test_a_voice_replaced_by_a_reload_leaves_once_the_conversation_takes_the_new_one() -> None:
    async with revoicing_from("first") as (revoiced, tasks):
        _ = await revoiced.revoicing.tried(revoiced.engines.opened("second"), revoiced.published, tasks)
        await revoiced.rebuilds.told.wait()
        revoiced.superseded.due()()
        await revoiced.engines.left("first")
        assert (revoiced.engines.closed, revoiced.revoicing.voices.engine.fingerprint) == (["first"], "second")


async def test_a_voice_with_the_running_fingerprint_takes_over_at_once_and_keeps_the_old_one_open() -> None:
    async with revoicing_from("first") as (revoiced, tasks):
        swapped = await revoiced.revoicing.tried(revoiced.engines.opened("first"), revoiced.published, tasks)
        await anyio.wait_all_tasks_blocked()
        assert (swapped, revoiced.engines.closed, revoiced.revoicing.voice.current) == (True, [], Engine("first"))


async def test_a_voice_with_the_running_fingerprint_leaves_the_old_one_once_taken() -> None:
    async with revoicing_from("first") as (revoiced, tasks):
        _ = await revoiced.revoicing.tried(revoiced.engines.opened("first"), revoiced.published, tasks)
        revoiced.superseded.due()()
        await revoiced.engines.left("first")
        assert revoiced.engines.closed == ["first"]


async def test_a_voice_that_cannot_speak_is_refused_and_the_running_one_stays() -> None:
    async with revoicing_from("first") as (revoiced, tasks):
        outcome = await revoiced.revoicing.tried(mute, revoiced.published, tasks)
        assert (outcome, revoiced.revoicing.voice.current) == (Refusal(reason="no voice: x"), Engine("first"))


async def test_a_newer_reload_drops_the_voice_still_voicing_its_clips() -> None:
    stuck = StuckOn("second")
    async with revoicing_from("first") as (revoiced, tasks):
        async with revoiced.revoicing.voices.following(stuck):
            _ = await revoiced.revoicing.tried(revoiced.engines.opened("second"), revoiced.published, tasks)
            await stuck.reached.wait()
            _ = await revoiced.revoicing.tried(revoiced.engines.opened("third"), revoiced.published, tasks)
            await revoiced.rebuilds.told.wait()
        await revoiced.engines.left("second")
        assert (revoiced.engines.closed, revoiced.revoicing.voices.engine.fingerprint) == (["second"], "third")


async def test_the_voice_taken_at_the_greeting_tells_it_is_rebuilt() -> None:
    async with revoicing_from("first") as (revoiced, _tasks):
        await revoiced.revoicing.taken()
        assert revoiced.rebuilds.told.is_set()
