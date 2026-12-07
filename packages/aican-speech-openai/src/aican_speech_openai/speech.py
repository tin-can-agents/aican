import logging
import math
import wave
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Protocol

import anyio
import httpx
import stamina
from aican_audio.pcm import SAMPLE_BYTES, boost, resample, resampling
from aican_audio.wav import read
from aican_speech.ports import SynthesisFailed

from aican_speech_openai.cache import CachedVoice
from aican_speech_openai.effects import METHOD

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from pathlib import Path

    from aican_audio.pcm import Resampling, Unresampled
    from aican_speech.ports import Cache

    from aican_speech_openai.readiness import Readiness

logger = logging.getLogger(__name__)

HEALTH_TIMEOUT: Final = 2.0
RATE_HEADER: Final = "X-Audio-Sample-Rate"
PCM_RATE: Final = 24000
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


def _whole_samples(pcm: bytes) -> tuple[bytes, bytes]:
    cut = len(pcm) - len(pcm) % SAMPLE_BYTES
    return pcm[:cut], pcm[cut:]


def _rate_of(response: httpx.Response) -> int:
    named = response.headers.get_list(RATE_HEADER)
    return int(named[0]) if named else PCM_RATE


def client(url: str, *, timeout: float, connect_timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=url, timeout=httpx.Timeout(timeout, connect=connect_timeout))


async def _unheard(_pcm: bytes) -> None:
    return None


async def _hear_some(hear: Callable[[bytes], Awaitable[None]], pcm: bytes) -> None:
    if pcm:
        await hear(pcm)


def _failed(sentence: str, error: Exception) -> SynthesisFailed:
    return SynthesisFailed(sentence=sentence, reason=f"{type(error).__name__}: {error}")


async def health_answers(client: httpx.AsyncClient, health: str) -> bool:
    if not health:
        return True
    try:
        response = await client.get(health, timeout=HEALTH_TIMEOUT)
    except httpx.HTTPError:
        return False
    return response.is_success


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
    cache_directory: Path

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
                    shaping = self._shaping(_rate_of(response))
                    rest = b""
                    async for chunk in response.aiter_bytes():
                        first_audio.deadline = math.inf
                        whole, rest = _whole_samples(rest + chunk)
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
        return CachedVoice(voice=self._voiced, directory=self.cache_directory / name, key=self.fingerprint)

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
