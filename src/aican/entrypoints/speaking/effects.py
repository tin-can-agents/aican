import logging
from contextlib import aclosing
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

from aican_effect.discovery import effect_adapter

from aican.entrypoints.adapters import adapter_of, context_of, section_of
from aican.entrypoints.lifecycle import Draining, switched

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Iterator, Mapping
    from contextlib import AbstractAsyncContextManager, AsyncExitStack

    from aican_effect.ports import Effect, Effects
    from aican_kernel.adapter import Publish

    from aican.configuration.settings import ChannelSettings, ChannelsSettings, EffectsSettings
    from aican.entrypoints.lifecycle import Switched
    from aican.features.conversation.abilities.hold_conversation.domain.ports import Recordings
    from aican.features.speaking.abilities.relay_tools.domain.ports import Sound

logger = logging.getLogger(__name__)

EFFECTS: Final = "effects"
CLIP: Final = "clip"
HOLD_MUSIC: Final = "hold_music"
STARTUP_MUSIC: Final = "startup_music"
CHANNELS: Final[Mapping[str, str]] = {
    CLIP: "clip",
    "programs": "programs",
    "alarm": "alarm",
    "notification": "notification",
    HOLD_MUSIC: "hold_music",
}


def opened_effects(settings: EffectsSettings, publish: Publish) -> AbstractAsyncContextManager[Effects]:
    adapter = adapter_of(effect_adapter, settings, EFFECTS)
    return adapter.opened(section_of(settings), context_of(EFFECTS, publish, partial(section_of, settings)))


def _chosen(settings: ChannelsSettings, producer: str) -> EffectsSettings:
    return cast("ChannelSettings", getattr(settings, CHANNELS[producer])).effects


class Following:
    def __init__(self, switch: Switched[Effects]) -> None:
        self._switch: Switched[Effects] = switch
        self._effects: Effects = switch.current
        self._effect: Effect = self._effects.started()

    def push(self, pcm: bytes, /) -> bytes:
        rest = b""
        if self._switch.current is not self._effects:
            rest = self._effect.end()
            self._effects = self._switch.current
            self._effect = self._effects.started()
        return rest + self._effect.push(pcm)

    def end(self) -> bytes:
        return self._effect.end()


@dataclass(frozen=True, slots=True, kw_only=True)
class ChannelEffects:
    switches: Mapping[str, Switched[Effects]]
    publish: Publish

    def started(self, producer: str, /) -> Effect:
        return Following(self.switches[producer])

    async def reload(self, running: ChannelsSettings, loaded: ChannelsSettings) -> bool:
        changed = [each for each in self.switches if _chosen(running, each) != _chosen(loaded, each)]
        try:
            for producer in changed:
                await self.switches[producer].switch(opened_effects(_chosen(loaded, producer), self.publish))
        except (LookupError, OSError, RuntimeError, ValueError) as error:
            logger.warning("the effects of the channels are kept, the new ones could not start: %s", error)
            return False
        if changed:
            logger.info("effects rebuilt: %s", ", ".join(changed))
        return True


async def entered_effects(
    adapters: AsyncExitStack, settings: ChannelsSettings, *, drain_after: float, publish: Publish
) -> ChannelEffects:
    draining = Draining(port=EFFECTS, after=drain_after)
    switches = {
        producer: await adapters.enter_async_context(
            switched(opened_effects(_chosen(settings, producer), publish), draining)
        )
        for producer in CHANNELS
    }
    return ChannelEffects(switches=switches, publish=publish)


type Started = Callable[[], Effect]


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectedRecordings:
    recordings: Recordings
    started: Started

    async def __call__(self, path: str, hear: Callable[[bytes], Awaitable[None]], /) -> bool:
        effect = self.started()

        async def through(pcm: bytes) -> None:
            await _heard(hear, effect.push(pcm))

        whole = await self.recordings(path, through)
        await _heard(hear, effect.end())
        return whole


async def _heard(hear: Callable[[bytes], Awaitable[None]], pcm: bytes) -> None:
    if pcm:
        await hear(pcm)


@dataclass(frozen=True, slots=True, kw_only=True)
class EffectedSound:
    sound: Sound
    started: Started

    async def heard(self) -> AsyncGenerator[bytes]:
        effect = self.started()
        async with aclosing(self.sound.heard()) as heard:
            async for pcm in heard:
                yield effect.push(pcm)
        yield effect.end()


def effected_frames[U](frames: Iterator[bytes | U], started: Started) -> Iterator[bytes | U]:
    effect = started()
    for frame in frames:
        yield effect.push(frame) if isinstance(frame, bytes) else frame
    yield from (rest for rest in (effect.end(),) if rest)
