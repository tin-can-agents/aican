from contextlib import nullcontext

import pytest
from aican_acknowledgement.ports import Acknowledgement
from aican_kernel.bus import Bus

from aican.configuration.language import language_pack
from aican.configuration.settings import Settings
from aican.entrypoints.lifecycle import switched
from aican.entrypoints.speaking.speech import Voices
from aican.entrypoints.understanding.acknowledging import AcknowledgementKit, rebuilt_acknowledgement
from tests.entrypoints.conftest import DRAINING, VOICED, Acknowledging, SettingsOf

pytestmark = pytest.mark.anyio


def ignored(_report: object) -> None:
    return None


async def reloaded(running: Settings, loaded: Settings) -> tuple[Settings, bool]:
    first = Acknowledging()
    kit = AcknowledgementKit(language=language_pack("en"), voices=Voices(VOICED), telemetry=ignored)
    async with switched(nullcontext[Acknowledgement](first), DRAINING) as switch:
        taken = await rebuilt_acknowledgement(switch, kit, running, loaded, Bus(buffer=8))
        return taken, switch.current is first


async def test_the_acknowledgement_is_left_alone_when_its_section_did_not_change(settings_of: SettingsOf) -> None:
    running = settings_of()
    assert await reloaded(running, running) == (running, True)


async def test_the_acknowledgement_is_rebuilt_when_its_section_changed(settings_of: SettingsOf) -> None:
    running = settings_of(acknowledgement={"adapter": "before"})
    loaded = settings_of(acknowledgement={"adapter": "router", "fallback": "router"})
    assert await reloaded(running, loaded) == (loaded, False)


async def test_an_acknowledgement_that_cannot_start_leaves_the_running_one(settings_of: SettingsOf) -> None:
    running = settings_of()
    loaded = settings_of(acknowledgement={"adapter": "no-such-acknowledgement", "fallback": "no-such-acknowledgement"})
    assert await reloaded(running, loaded) == (running, True)
