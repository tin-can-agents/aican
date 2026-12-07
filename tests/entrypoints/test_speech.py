from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Final

import pytest
from aican_acknowledgement.ports import Voice
from aican_kernel.adapter import Context, Schema, Section
from aican_kernel.discovery import Unfit, Unknown
from aican_kernel.events import Event, Starting, Stopped
from aican_kernel.problems import Problem
from aican_speech.ports import Cache, SpeechAdapter, Synthesis, SynthesisFailed

from aican.configuration.language import language_pack
from aican.configuration.settings import Settings, SpeechSynthesisSettings
from aican.entrypoints import speech
from aican.entrypoints.speech import (
    SPEECH_SYNTHESIS,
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


def settings_of(
    synthesis: dict[str, object] | None = None, post_processing: dict[str, object] | None = None
) -> Settings:
    return Settings.model_validate(
        {
            "transport": MUMBLE,
            "speech_synthesis": synthesis or {},
            "post_processing": post_processing or {},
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
        await context.publish(Starting(brick=context.brick))
        try:
            yield Voiced()
        finally:
            await context.publish(Stopped(brick=context.brick))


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
        {"speed": 1.2},
    )
    section = section_of(settings, FRENCH)
    assert (section["model"], section["gain"], section["cache_directory"], section["language_voice"]) == (
        "other",
        1.5,
        "/var/cache/aican",
        FRENCH.voice,
    )


def test_the_section_handed_over_holds_what_the_core_still_reads_of_the_post_processing() -> None:
    section = section_of(settings_of(post_processing={"speed": 1.2}), FRENCH)
    assert isinstance(section["post_processing"], dict)
    assert section["post_processing"]["speed"] == 1.2


def test_the_table_of_another_adapter_is_not_handed_over() -> None:
    settings = SpeechSynthesisSettings.model_validate({"openai": {"model": "a"}, "other": {"model": "b"}})
    assert (
        section_of(Settings.model_validate({"transport": MUMBLE, "speech_synthesis": settings}), FRENCH)["model"] == "a"
    )


@pytest.mark.anyio
async def test_the_adapter_is_opened_with_its_brick_and_its_section(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = Opened()
    installed(monkeypatch, adapter)
    told = Told()
    async with opened_speech(settings_of(), FRENCH, told) as synthesis:
        assert isinstance(synthesis, Voiced)
    assert (adapter.bricks, [type(event) for event in told]) == ([SPEECH_SYNTHESIS], [Starting, Stopped])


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
