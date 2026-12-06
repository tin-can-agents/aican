from contextlib import aclosing
from typing import TYPE_CHECKING

from aican.features.speaking.abilities.relay_tools.domain.captured import audible

if TYPE_CHECKING:
    from aican.features.speaking.abilities.relay_tools.domain.ports import Sound, Speaker


async def relay_tools(sound: Sound, speaker: Speaker) -> None:
    async with aclosing(sound.heard()) as heard:
        async for pcm in heard:
            if audible(pcm):
                speaker.play(pcm)
