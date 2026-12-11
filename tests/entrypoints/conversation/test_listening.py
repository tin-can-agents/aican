import pytest

from aican.entrypoints.conversation.listening import ListeningSwitch, paused_sound, resumed_sound
from aican.features.speaking.abilities.mix.domain.channels import Kind
from tests.entrypoints.conftest import Wire, Wired

pytestmark = pytest.mark.anyio


def switch_of(wired: Wired) -> ListeningSwitch:
    return ListeningSwitch(
        player=wired.pipeline.audio_out.player,
        recording=wired.tunable.kit.sides.recording,
        running=wired.tunable.running,
    )


def switched(wired: Wired) -> tuple[bool, bool, bool]:
    return (
        wired.pipeline.audio_out.player.mix.listening_paused,
        wired.tunable.kit.sides.recording.suspended,
        wired.tunable.running.listening_paused,
    )


def signalled(wired: Wired) -> bytes:
    return wired.pipeline.audio_out.player.mix.sounds[Kind.SIGNAL].pcm


async def test_a_pause_stills_the_mix_the_recording_and_what_is_heard(wire: Wire) -> None:
    async with wire() as wired:
        switch_of(wired).pause()
        assert switched(wired) == (True, True, True)


async def test_a_resume_gives_back_the_mix_the_recording_and_what_is_heard(wire: Wire) -> None:
    async with wire() as wired:
        switch = switch_of(wired)
        switch.pause()
        switch.resume()
        assert switched(wired) == (False, False, False)


async def test_a_pause_is_signalled_by_its_sound(wire: Wire) -> None:
    async with wire() as wired:
        switch_of(wired).pause()
        assert signalled(wired) == paused_sound()


async def test_a_resume_is_signalled_by_its_sound(wire: Wire) -> None:
    async with wire() as wired:
        switch_of(wired).resume()
        assert signalled(wired) == resumed_sound()


async def test_the_sound_of_a_pause_is_heard_through_it(wire: Wire) -> None:
    async with wire() as wired:
        player = wired.pipeline.audio_out.player
        player.play(Kind.VOICE, b"\x01\x00" * 48_000)
        switch_of(wired).pause()
        heard = player(len(paused_sound()), 0.0)
        assert (any(heard), player.queued(Kind.SIGNAL), player.queued(Kind.VOICE)) == (True, 0, 96_000)


def test_a_pause_and_a_resume_sound_different() -> None:
    assert paused_sound() != resumed_sound()
