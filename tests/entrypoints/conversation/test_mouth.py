from contextlib import nullcontext

import pytest
from aican_transport.audio import RATE

from aican.configuration.language import language_pack
from aican.entrypoints.conversation.mouth import mouth_of, now
from aican.entrypoints.hearing.hearing import end_of_turn_of
from aican.features.conversation.abilities.hold_conversation.domain.assistant import Prompt
from aican.features.speaking.domain.text import sentences_of
from tests.entrypoints.conftest import SOUND, Voiced, Wire

pytestmark = pytest.mark.anyio

ENGLISH = language_pack("en")
OTHER = Voiced(fingerprint="another")


async def test_the_mouth_starts_with_what_the_settings_and_the_language_say(wire: Wire) -> None:
    async with wire(hold_music={"adapter": "none", "delay": 7.0}) as wired:
        mouth = wired.tunable.base
        assert (mouth.rate, mouth.hold_music_delay, mouth.end_of_turn, mouth.unanswered, mouth.unanswered_after) == (
            RATE,
            7.0,
            end_of_turn_of(wired.settings.end_of_turn),
            sentences_of(ENGLISH.unanswered),
            30.0,
        )


async def test_the_mouth_asks_the_agent_through_what_follows_its_stops(wire: Wire) -> None:
    async with wire() as wired:
        await wired.tunable.base.assistant.prompt(Prompt(text="stop", interrupted=False, notes=()))
        assert (wired.agent.asked, wired.flag.up) == (["stop"], True)


async def test_the_mouth_says_the_announcements_voiced_by_its_voice(wire: Wire) -> None:
    async with wire() as wired:
        assert wired.tunable.base.voice_lost() == (ENGLISH.voice_lost, SOUND)


async def test_a_rebuilt_mouth_no_longer_says_what_another_voice_recorded(wire: Wire) -> None:
    async with wire() as wired:
        await wired.pipeline.after_the_agent.revoicing.voice.switch(nullcontext(OTHER))
        assert mouth_of(wired.tunable.base, wired.pipeline).voice_lost() is None


async def test_a_rebuilt_mouth_keeps_what_no_reload_rebuilds(wire: Wire) -> None:
    async with wire() as wired:
        base = wired.tunable.base
        rebuilt = mouth_of(base, wired.pipeline)
        assert (rebuilt.assistant, rebuilt.speaker, rebuilt.news) == (base.assistant, base.speaker, base.news)


def test_the_time_an_order_ran_is_told_with_its_zone() -> None:
    assert now().tzinfo is not None


async def test_the_music_the_mouth_stops_is_the_one_listened_to(wire: Wire) -> None:
    async with wire() as wired:
        assert wired.tunable.base.requested_music is wired.pipeline.audio_out.music.background
