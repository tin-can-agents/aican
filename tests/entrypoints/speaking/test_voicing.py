from contextlib import AsyncExitStack

import anyio
import pytest
from aican_kernel.bus import Bus

from aican.configuration.language import language_pack
from aican.configuration.settings import Settings
from aican.entrypoints.lifecycle import switched
from aican.entrypoints.speaking.speech import Revoicing, Voices, opened_speech
from aican.entrypoints.speaking.voicing import entered_speakers, rebuilt_voice, wording_of
from aican.entrypoints.understanding.acknowledging import AcknowledgementKit
from aican.features.speaking.abilities.announce.domain.wording import every_sentence
from tests.entrypoints.conftest import DRAINING, VOICED, SettingsOf, speech_server

pytestmark = pytest.mark.anyio

ENGLISH = language_pack("en")


def speaking(url: str, **table: object) -> dict[str, object]:
    return {"adapter": "openai", "openai": {"url": url, "health": "", **table}}


async def revoiced(running: Settings, loaded: Settings) -> tuple[Settings, bool, bool]:
    bus = Bus(buffer=16)
    outcomes: list[tuple[Settings, bool, bool]] = []

    async def rebuilt() -> None:
        return None

    async with (
        switched(opened_speech(running, ENGLISH, bus.publish), DRAINING) as voice,
        anyio.create_task_group() as tasks,
    ):
        revoicing = Revoicing(Voices(voice.current), voice, rebuilt)
        first = voice.current
        taken, swapped = await rebuilt_voice(revoicing, ENGLISH, (running, loaded), bus, tasks)
        outcomes.append((taken, swapped, revoicing.voices.target is not first))
    return outcomes[0]


async def test_the_voice_is_left_alone_when_its_section_did_not_change(settings_of: SettingsOf) -> None:
    async with speech_server() as url:
        running = settings_of(speech_synthesis=speaking(url))
        assert await revoiced(running, running) == (running, False, False)


async def test_a_voice_that_sounds_the_same_takes_over_at_once(settings_of: SettingsOf) -> None:
    async with speech_server() as url:
        loaded = settings_of(speech_synthesis=speaking(url, timeout=60.0))
        assert await revoiced(settings_of(speech_synthesis=speaking(url)), loaded) == (loaded, True, True)


async def test_a_voice_that_sounds_otherwise_takes_over_once_its_clips_are_voiced(settings_of: SettingsOf) -> None:
    async with speech_server() as url:
        loaded = settings_of(speech_synthesis=speaking(url, model="another"))
        assert await revoiced(settings_of(speech_synthesis=speaking(url)), loaded) == (loaded, False, True)


async def test_a_voice_that_cannot_speak_leaves_the_running_one(settings_of: SettingsOf) -> None:
    async with speech_server() as url:
        running = settings_of(speech_synthesis=speaking(url))
        loaded = settings_of(speech_synthesis=speaking("http://127.0.0.1:9"))
        assert await revoiced(running, loaded) == (running, False, False)


def ignored(_report: object) -> None:
    return None


async def test_the_announcements_already_voiced_are_ready_at_once(settings_of: SettingsOf) -> None:
    kit = AcknowledgementKit(language=ENGLISH, voices=Voices(VOICED), telemetry=ignored)
    settings = settings_of(acknowledgement={"adapter": "router", "fallback": "router"})
    async with AsyncExitStack() as adapters:
        spoken = await entered_speakers(adapters, settings, kit, Bus(buffer=8))
        ready = spoken.announcements.voices[VOICED.fingerprint]
    assert set(ready) == set(every_sentence(wording_of(ENGLISH)))
