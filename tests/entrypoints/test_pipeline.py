from contextlib import nullcontext

import pytest
from aican_transport.received import Frame, Speaker

from aican.entrypoints.lifecycle import switched
from aican.entrypoints.pipeline import heard_through, reference_loop
from aican.entrypoints.recording import Taps
from aican.entrypoints.side_channels import Recorded
from aican.features.recording.abilities.record.domain.ports import Audio
from aican.features.speaking.abilities.mix.domain.played import Played
from tests.entrypoints.conftest import DRAINING, Wire

pytestmark = pytest.mark.anyio

FRAME = Frame(pcm=b"\x01\x00", at=1.0, position=0, speaker=Speaker(id="me", name="Me"))
PLAYED = Played(pcm=b"\x01\x00", at=1.0)


async def test_a_frame_goes_through_the_recording_and_the_audio_in_to_the_listening(wire: Wire) -> None:
    heard: list[Frame] = []

    async def listening(frame: Frame) -> None:
        heard.append(frame)

    async with wire() as wired:
        await heard_through(wired.pipeline, wired.tunable.kit.sides.recording, listening)(FRAME)
    assert heard == [FRAME]


async def test_the_sound_played_goes_back_through_the_recording_to_the_audio_in(wire: Wire) -> None:
    played: list[Audio] = []
    taps = Taps(heard=played.append, played=played.append)
    async with wire() as wired, switched(nullcontext(taps), DRAINING) as switch:
        reference_loop(wired.pipeline.audio_in, Recorded(switch=switch))(PLAYED)
    assert played == [PLAYED]
