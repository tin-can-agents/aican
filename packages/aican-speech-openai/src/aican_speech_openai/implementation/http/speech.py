import logging
import math
import wave
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Protocol

import anyio
import httpx
import stamina
from aican_audio.pcm import boost, resample, resampling
from aican_audio.wav import read
from aican_speech.ports import SynthesisFailed

from aican_speech_openai.domain.samples import rate_of, whole_samples
from aican_speech_openai.implementation.http.client import health_answers

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from aican_audio.pcm import Resampling, Unresampled
    from aican_speech.ports import Cache, Shape, Shaping, Synthesis

logger = logging.getLogger(__name__)

RATE_HEADER: Final = "X-Audio-Sample-Rate"
SPEECH_ROUTE: Final = "/v1/audio/speech"
ADAPTER: Final = "openai-compatible"
LONGEST_WAIT_FOR_READINESS: Final = 0.5
NOT_ANSWERING_YET: Final = "the speech server does not answer yet"
NOT_VOICING: Final = "the speech server did not voice a sentence"


@dataclass(frozen=True, slots=True)
class Unshaped:
    @property
    def fingerprint(self) -> str:
        return ""

    def started(self) -> Shape:
        return self

    def push(self, pcm: bytes, /) -> bytes:
        return pcm

    def end(self) -> bytes:
        return b""

    def whole(self, pcm: bytes, /) -> bytes:
        return pcm


class Voice(Protocol):
    async def __call__(self, sentence: str, /) -> bytes | None: ...


class Clips(Protocol):
    def __call__(self, voice: Voice, name: str, key: str, /) -> Cache: ...


class Readiness(Protocol):
    async def succeeded(self) -> None: ...
    async def failed(self, message: str, detail: str) -> None: ...


class _NotReadyError(Exception):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class _Shaping:
    resampling: Resampling | Unresampled
    shape: Shape
    gain: float

    def push(self, pcm: bytes) -> bytes:
        return boost(self.shape.push(self.resampling.push(pcm)), self.gain)

    def end(self) -> bytes:
        return boost(self.shape.push(self.resampling.end()) + self.shape.end(), self.gain)


async def _unheard(_pcm: bytes) -> None:
    return None


async def _hear_some(hear: Callable[[bytes], Awaitable[None]], pcm: bytes) -> None:
    if pcm:
        await hear(pcm)


def _failed(sentence: str, error: Exception) -> SynthesisFailed:
    return SynthesisFailed(sentence=sentence, reason=f"{type(error).__name__}: {error}")


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenAICompatibleSpeech:
    client: httpx.AsyncClient
    model: str
    voice: str
    gain: float
    shaping: Shaping
    rate: int
    first_audio_timeout: float
    readiness: Readiness
    clips: Clips

    @property
    def fingerprint(self) -> str:
        return f"{ADAPTER} {self.model} {self.voice} {self.gain} {self.rate} {self.shaping.fingerprint}"

    @property
    def attributes(self) -> Mapping[str, str]:
        return {
            "aican.speech.model": self.model,
            "aican.speech.voice": self.voice,
            "aican.speech.effects": self.shaping.fingerprint,
        }

    def _payload(self, sentence: str, response_format: str) -> dict[str, str | bool]:
        return {"model": self.model, "input": sentence, "voice": self.voice, "response_format": response_format}

    def _shaping(self, rate: int) -> _Shaping:
        return _Shaping(resampling=resampling(rate, self.rate), shape=self.shaping.started(), gain=self.gain)

    async def _refused(self, sentence: str, error: Exception) -> SynthesisFailed:
        failed = _failed(sentence, error)
        await self.readiness.failed(NOT_VOICING, failed.reason)
        return failed

    async def whole(self, sentence: str, /) -> bytes | SynthesisFailed:
        try:
            response = (await self.client.post(SPEECH_ROUTE, json=self._payload(sentence, "wav"))).raise_for_status()
            pcm, rate = read(response.content)
            voiced = boost(self.shaping.whole(resample(pcm, from_rate=rate, to_rate=self.rate)), self.gain)
        except (httpx.HTTPError, wave.Error, ValueError) as error:
            return await self._refused(sentence, error)
        await self.readiness.succeeded()
        return voiced

    async def stream(self, sentence: str, hear: Callable[[bytes], Awaitable[None]], /) -> SynthesisFailed | None:
        payload = {**self._payload(sentence, "pcm"), "stream": True, "stream_format": "audio"}
        try:
            with anyio.fail_after(self.first_audio_timeout) as first_audio:
                async with self.client.stream("POST", SPEECH_ROUTE, json=payload) as response:
                    _ = response.raise_for_status()
                    shaping = self._shaping(rate_of(response.headers.get_list(RATE_HEADER)))
                    rest = b""
                    async for chunk in response.aiter_bytes():
                        first_audio.deadline = math.inf
                        whole, rest = whole_samples(rest + chunk)
                        await _hear_some(hear, shaping.push(whole))
                    await _hear_some(hear, shaping.end())
        except (httpx.HTTPError, ValueError, TimeoutError) as error:
            return await self._refused(sentence, error)
        await self.readiness.succeeded()
        return None

    async def _voiced(self, sentence: str, /) -> bytes | None:
        match await self.whole(sentence):
            case SynthesisFailed() as failed:
                logger.warning("no voice for %r: %s", failed.sentence, failed.reason)
                return None
            case pcm:
                return pcm

    def cache(self, name: str, /) -> Cache:
        return self.clips(self._voiced, name, self.fingerprint)

    def shaped(self, shaping: Shaping, /) -> Synthesis:
        return replace(self, shaping=shaping)

    async def _speaks(self, health: str, probe: str) -> bool:
        if not await health_answers(self.client, health):
            await self.readiness.failed(NOT_ANSWERING_YET, health)
            return False
        return await self.stream(probe, _unheard) is None

    async def announce(self, health: str, probe: str) -> None:
        async for attempt in stamina.retry_context(
            on=_NotReadyError, attempts=None, timeout=None, wait_max=LONGEST_WAIT_FOR_READINESS
        ):
            with attempt:
                if not await self._speaks(health, probe):
                    raise _NotReadyError
