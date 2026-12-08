import logging
import math
import wave
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

import anyio
import httpx
import stamina
from aican_audio.pcm import boost, resample, resampling
from aican_audio.wav import read
from aican_speech.ports import SynthesisFailed

from aican_speech_openai.domain.pace import METHOD
from aican_speech_openai.domain.samples import rate_of, whole_samples
from aican_speech_openai.implementation.http.client import health_answers

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from aican_audio.pcm import Resampling, Unresampled
    from aican_speech.ports import Cache

logger = logging.getLogger(__name__)

RATE_HEADER: Final = "X-Audio-Sample-Rate"
SPEECH_ROUTE: Final = "/v1/audio/speech"
ADAPTER: Final = "openai-compatible"
LONGEST_WAIT_FOR_READINESS: Final = 0.5
NOT_ANSWERING_YET: Final = "the speech server does not answer yet"
NOT_VOICING: Final = "the speech server did not voice a sentence"


class Effect(Protocol):
    def push(self, pcm: bytes, /) -> bytes: ...
    def end(self) -> bytes: ...


class PostProcessing(Protocol):
    @property
    def fingerprint(self) -> str: ...
    def __call__(self, rate: int, /) -> Effect: ...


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
    effect: Effect
    resampling: Resampling | Unresampled
    gain: float

    def push(self, pcm: bytes) -> bytes:
        return boost(self.resampling.push(self.effect.push(pcm)), self.gain)

    def end(self) -> bytes:
        return boost(self.resampling.push(self.effect.end()) + self.resampling.end(), self.gain)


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
    post_processing: PostProcessing
    rate: int
    first_audio_timeout: float
    readiness: Readiness
    clips: Clips

    @property
    def fingerprint(self) -> str:
        return f"{ADAPTER} {self.model} {self.voice} {self.gain} {self.rate} {self.post_processing.fingerprint}"

    @property
    def attributes(self) -> Mapping[str, str]:
        return {"aican.speech.model": self.model, "aican.speech.voice": self.voice, "aican.speech.pace": METHOD}

    def _payload(self, sentence: str, response_format: str) -> dict[str, str | bool]:
        return {"model": self.model, "input": sentence, "voice": self.voice, "response_format": response_format}

    def _shaping(self, rate: int) -> _Shaping:
        return _Shaping(effect=self.post_processing(rate), resampling=resampling(rate, self.rate), gain=self.gain)

    async def _refused(self, sentence: str, error: Exception) -> SynthesisFailed:
        failed = _failed(sentence, error)
        await self.readiness.failed(NOT_VOICING, failed.reason)
        return failed

    async def whole(self, sentence: str, /) -> bytes | SynthesisFailed:
        try:
            response = (await self.client.post(SPEECH_ROUTE, json=self._payload(sentence, "wav"))).raise_for_status()
            pcm, rate = read(response.content)
            effect = self.post_processing(rate)
            processed = effect.push(pcm) + effect.end()
            voiced = boost(resample(processed, from_rate=rate, to_rate=self.rate), self.gain)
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
