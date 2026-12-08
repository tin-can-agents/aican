import json
import socket
from collections.abc import AsyncIterator, Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from typing import cast

import anyio
import httpx
import numpy as np
import pytest
import stamina
from aican_audio.wav import encode
from aican_speech.ports import Synthesis, SynthesisFailed
from aican_speech_openai.implementation.http.client import client
from aican_speech_openai.implementation.http.speech import (
    NOT_ANSWERING_YET,
    Effect,
    OpenAICompatibleSpeech,
    PostProcessing,
    Voice,
)

pytestmark = pytest.mark.anyio

REFUSED = "connection refused"
SAMPLES = np.array([1000, -1000], dtype=np.int16).tobytes()
OTHER_SAMPLES = np.array([500, -500], dtype=np.int16).tobytes()
TENTH_OF_A_SECOND_AT_24_KHZ = bytes(4800)
WHOLE_TIMEOUT = 120.0
SHORT_TIMEOUT = 0.1
LONGER_THAN_THE_SHORT_TIMEOUT = 0.3
LONG_TIMEOUT = 10.0


@dataclass(frozen=True)
class KeptEffect:
    def push(self, pcm: bytes) -> bytes:
        return pcm

    def end(self) -> bytes:
        return b""


@dataclass(frozen=True)
class HalvedEffect:
    def push(self, pcm: bytes) -> bytes:
        return pcm[: len(pcm) // 2]

    def end(self) -> bytes:
        return b""


@dataclass(frozen=True)
class TailedEffect:
    def push(self, pcm: bytes) -> bytes:
        return pcm

    def end(self) -> bytes:
        return SAMPLES


@dataclass
class Processing:
    effect: Effect = field(default_factory=KeptEffect)
    fingerprint: str = "kept"
    asked: list[int] = field(default_factory=list)

    def __call__(self, rate: int) -> Effect:
        self.asked.append(rate)
        return self.effect


def unchanged() -> Processing:
    return Processing()


def halved() -> Processing:
    return Processing(effect=HalvedEffect())


def tailed() -> Processing:
    return Processing(effect=TailedEffect())


@dataclass
class Told:
    said: list[str] = field(default_factory=list[str])
    failures: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])

    async def succeeded(self) -> None:
        self.said.append("ready")

    async def failed(self, message: str, detail: str) -> None:
        self.said.append("failed")
        self.failures.append((message, detail))


@dataclass
class Kept:
    voice: Voice
    name: str
    key: str

    async def __call__(self, sentence: str, /) -> bytes | None:
        return await self.voice(sentence)

    async def stored(self, _sentence: str, /) -> bytes | None:
        return None

    async def prune(self) -> None:
        return None


@dataclass
class Clips:
    kept: list[Kept] = field(default_factory=list[Kept])

    def __call__(self, voice: Voice, name: str, key: str, /) -> Kept:
        self.kept.append(Kept(voice=voice, name=name, key=key))
        return self.kept[-1]


def engine(
    handler: httpx.MockTransport,
    gain: float = 1.0,
    post_processing: PostProcessing | None = None,
    told: Told | None = None,
    clips: Clips | None = None,
) -> OpenAICompatibleSpeech:
    return OpenAICompatibleSpeech(
        client=httpx.AsyncClient(transport=handler, base_url="http://speech"),
        model="mistralai/Voxtral-4B-TTS-2603",
        voice="fr_female",
        gain=gain,
        post_processing=unchanged() if post_processing is None else post_processing,
        rate=48000,
        first_audio_timeout=WHOLE_TIMEOUT,
        readiness=Told() if told is None else told,
        clips=Clips() if clips is None else clips,
    )


def answering_wav(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=encode(SAMPLES, rate=48000), request=request)


SPEECH_REQUEST = {
    "model": "mistralai/Voxtral-4B-TTS-2603",
    "input": "Hello.",
    "voice": "fr_female",
    "response_format": "wav",
}


def answering_only_the_speech_request(request: httpx.Request) -> httpx.Response:
    expected = request.url.path == "/v1/audio/speech" and json.loads(request.content) == SPEECH_REQUEST
    return answering_wav(request) if expected else httpx.Response(400, request=request)


def answering_at_24_khz(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=encode(TENTH_OF_A_SECOND_AT_24_KHZ, rate=24000), request=request)


def failing(request: httpx.Request) -> httpx.Response:
    return httpx.Response(500, request=request)


def refusing(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(REFUSED, request=request)


def healthy(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200 if request.url.path == "/health" else 404)


async def test_synthesis_returns_the_audio_of_the_sentence() -> None:
    assert await engine(httpx.MockTransport(answering_wav)).whole("Hello.") == SAMPLES


async def test_synthesis_applies_the_gain() -> None:
    assert await engine(httpx.MockTransport(answering_wav), gain=2.0).whole("Hello.") != SAMPLES


def voice(whole: bytes | SynthesisFailed) -> bytes:
    assert isinstance(whole, bytes)
    return whole


async def test_synthesis_asks_the_openai_compatible_speech_endpoint() -> None:
    assert await engine(httpx.MockTransport(answering_only_the_speech_request)).whole("Hello.") == SAMPLES


async def test_synthesis_post_processes_the_audio_at_the_rate_of_the_server() -> None:
    processing = Processing()
    _ = await engine(httpx.MockTransport(answering_at_24_khz), post_processing=processing).whole("Hello.")
    assert processing.asked == [24000]


async def test_synthesis_resamples_the_post_processed_audio_to_the_rate_of_the_engine() -> None:
    pcm = await engine(httpx.MockTransport(answering_at_24_khz), post_processing=halved()).whole("Hello.")
    assert len(voice(pcm)) == len(TENTH_OF_A_SECOND_AT_24_KHZ)


async def test_a_server_error_is_a_synthesis_failure() -> None:
    assert isinstance(await engine(httpx.MockTransport(failing)).whole("Hello."), SynthesisFailed)


async def test_a_synthesis_failure_names_its_sentence_and_the_error() -> None:
    assert await engine(httpx.MockTransport(refusing)).whole("Hello.") == SynthesisFailed(
        sentence="Hello.", reason=f"ConnectError: {REFUSED}"
    )


async def test_an_unreachable_server_is_a_synthesis_failure() -> None:
    assert isinstance(await engine(httpx.MockTransport(refusing)).whole("Hello."), SynthesisFailed)


async def test_synthesis_keeps_the_audio_the_post_processing_gives_back_at_its_end() -> None:
    assert await engine(httpx.MockTransport(answering_wav), post_processing=tailed()).whole("Hello.") == SAMPLES * 2


async def pieces(*chunks: bytes) -> AsyncIterator[bytes]:
    for chunk in chunks:
        yield chunk


async def broken_after(chunk: bytes) -> AsyncIterator[bytes]:
    yield chunk
    raise httpx.ReadError(REFUSED)


STREAM_REQUEST = {**SPEECH_REQUEST, "response_format": "pcm", "stream": True, "stream_format": "audio"}


def streaming(*chunks: bytes, rate: str | None = "48000") -> httpx.MockTransport:
    def answer(request: httpx.Request) -> httpx.Response:
        expected = request.url.path == "/v1/audio/speech" and json.loads(request.content) == STREAM_REQUEST
        headers = {} if rate is None else {"X-Audio-Sample-Rate": rate}
        return httpx.Response(200 if expected else 400, headers=headers, content=pieces(*chunks), request=request)

    return httpx.MockTransport(answer)


def breaking_after(chunk: bytes) -> httpx.MockTransport:
    return httpx.MockTransport(
        lambda request: httpx.Response(
            200, headers={"X-Audio-Sample-Rate": "48000"}, content=broken_after(chunk), request=request
        )
    )


@dataclass
class Ear:
    heard: list[bytes] = field(default_factory=list)

    async def __call__(self, pcm: bytes) -> None:
        self.heard.append(pcm)


async def heard_from(speech: OpenAICompatibleSpeech) -> list[bytes]:
    ear = Ear()
    _ = await speech.stream("Hello.", ear)
    return ear.heard


async def streamed(speech: OpenAICompatibleSpeech) -> SynthesisFailed | None:
    return await speech.stream("Hello.", Ear())


async def test_a_streamed_voice_is_heard_piece_by_piece() -> None:
    assert await heard_from(engine(streaming(SAMPLES, OTHER_SAMPLES))) == [SAMPLES, OTHER_SAMPLES]


async def test_a_piece_cut_inside_a_sample_is_heard_once_the_sample_is_whole() -> None:
    assert await heard_from(engine(streaming(SAMPLES[:1], SAMPLES[1:]))) == [SAMPLES]


async def test_the_streamed_voice_gets_the_gain() -> None:
    assert await heard_from(engine(streaming(SAMPLES), gain=2.0)) != [SAMPLES]


async def test_the_audio_the_post_processing_gives_back_at_the_end_is_heard_last() -> None:
    assert await heard_from(engine(streaming(OTHER_SAMPLES), post_processing=tailed())) == [OTHER_SAMPLES, SAMPLES]


async def test_the_streamed_voice_is_post_processed_at_the_rate_the_server_names() -> None:
    processing = Processing()
    _ = await heard_from(engine(streaming(SAMPLES, rate="24000"), post_processing=processing))
    assert processing.asked == [24000]


async def test_a_server_naming_no_rate_streams_at_24_khz() -> None:
    processing = Processing()
    _ = await heard_from(engine(streaming(SAMPLES, rate=None), post_processing=processing))
    assert processing.asked == [24000]


async def test_the_streamed_voice_is_resampled_to_the_rate_of_the_engine() -> None:
    heard = await heard_from(engine(streaming(TENTH_OF_A_SECOND_AT_24_KHZ, rate="24000")))
    assert len(b"".join(heard)) == len(TENTH_OF_A_SECOND_AT_24_KHZ) * 2


async def test_a_refused_stream_is_a_synthesis_failure() -> None:
    assert isinstance(await streamed(engine(httpx.MockTransport(failing))), SynthesisFailed)


async def test_a_rate_that_is_not_a_number_is_a_synthesis_failure() -> None:
    assert isinstance(await streamed(engine(streaming(SAMPLES, rate="fast"))), SynthesisFailed)


async def test_a_stream_broken_midway_is_a_synthesis_failure() -> None:
    assert isinstance(await streamed(engine(breaking_after(SAMPLES))), SynthesisFailed)


async def test_a_stream_broken_midway_keeps_the_voice_already_heard() -> None:
    assert await heard_from(engine(breaking_after(SAMPLES))) == [SAMPLES]


@contextmanager
def listening(backlog: int) -> Generator[socket.socket]:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(backlog)
        yield server


def address_of(server: socket.socket) -> tuple[str, int]:
    return cast("tuple[str, int]", server.getsockname())


def knocking(server: socket.socket, stack: ExitStack) -> None:
    knock = stack.enter_context(socket.socket())
    knock.settimeout(0.0)
    _ = knock.connect_ex(address_of(server))


def url_of(server: socket.socket) -> str:
    host, port = address_of(server)
    return f"http://{host}:{port}"


@contextmanager
def unreachable() -> Generator[str]:
    with listening(0) as server, ExitStack() as stack:
        knocking(server, stack)
        knocking(server, stack)
        yield url_of(server)


@contextmanager
def accepting_but_silent() -> Generator[str]:
    with listening(8) as server:
        yield url_of(server)


async def held_before(*chunks: bytes) -> AsyncIterator[bytes]:
    await anyio.sleep(LONGER_THAN_THE_SHORT_TIMEOUT)
    for chunk in chunks:
        yield chunk


async def pausing_after(first: bytes, then: bytes) -> AsyncIterator[bytes]:
    yield first
    await anyio.sleep(LONGER_THAN_THE_SHORT_TIMEOUT)
    yield then


def answering_with(content: AsyncIterator[bytes]) -> httpx.MockTransport:
    return httpx.MockTransport(
        lambda request: httpx.Response(200, headers={"X-Audio-Sample-Rate": "48000"}, content=content, request=request)
    )


async def answering_late(request: httpx.Request) -> httpx.Response:
    await anyio.sleep(SHORT_TIMEOUT)
    return httpx.Response(200, headers={"X-Audio-Sample-Rate": "48000"}, content=pieces(SAMPLES), request=request)


def waiting_long_for_the_first_audio(url: str, connect_timeout: float) -> OpenAICompatibleSpeech:
    return replace(SPEECH, client=client(url, timeout=WHOLE_TIMEOUT, connect_timeout=connect_timeout))


def waiting_long_for_the_connection(url: str) -> OpenAICompatibleSpeech:
    return replace(
        SPEECH,
        client=client(url, timeout=WHOLE_TIMEOUT, connect_timeout=WHOLE_TIMEOUT),
        first_audio_timeout=SHORT_TIMEOUT,
    )


async def test_an_unreachable_server_gives_up_the_sentence_after_the_connect_timeout() -> None:
    with unreachable() as url, anyio.fail_after(LONG_TIMEOUT):
        assert isinstance(
            await streamed(waiting_long_for_the_first_audio(url, connect_timeout=SHORT_TIMEOUT)), SynthesisFailed
        )


async def test_an_unreachable_server_gives_up_the_whole_voice_after_the_connect_timeout() -> None:
    with unreachable() as url, anyio.fail_after(LONG_TIMEOUT):
        assert isinstance(
            await waiting_long_for_the_first_audio(url, connect_timeout=SHORT_TIMEOUT).whole("Hello."),
            SynthesisFailed,
        )


async def test_a_server_that_accepts_but_never_answers_gives_up_the_sentence_after_the_first_audio_timeout() -> None:
    with accepting_but_silent() as url, anyio.fail_after(LONG_TIMEOUT):
        assert isinstance(await streamed(waiting_long_for_the_connection(url)), SynthesisFailed)


async def test_a_server_that_answers_without_audio_gives_up_the_sentence_after_the_first_audio_timeout() -> None:
    speech = replace(engine(answering_with(held_before(SAMPLES))), first_audio_timeout=SHORT_TIMEOUT)
    with anyio.fail_after(LONG_TIMEOUT):
        assert isinstance(await streamed(speech), SynthesisFailed)


async def test_a_slow_server_whose_first_audio_comes_in_time_is_heard() -> None:
    speech = replace(engine(httpx.MockTransport(answering_late)), first_audio_timeout=LONG_TIMEOUT)
    assert await heard_from(speech) == [SAMPLES]


async def test_a_pause_after_the_first_audio_longer_than_the_first_audio_timeout_is_heard_whole() -> None:
    speech = replace(engine(answering_with(pausing_after(SAMPLES, OTHER_SAMPLES))), first_audio_timeout=SHORT_TIMEOUT)
    assert await heard_from(speech) == [SAMPLES, OTHER_SAMPLES]


def client_of(handler: httpx.MockTransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=handler, base_url="http://speech")


def healthy_after(*statuses: int) -> httpx.MockTransport:
    answers = iter(statuses)
    return httpx.MockTransport(lambda _request: httpx.Response(next(answers), content=SAMPLES))


async def test_an_engine_that_answers_at_start_says_it_is_ready() -> None:
    told = Told()
    await engine(healthy_after(200, 200), told=told).announce("/health", "Hello.")
    assert told.said == ["ready"]


async def test_an_engine_without_a_health_route_says_ready_at_once() -> None:
    told = Told()
    await engine(healthy_after(200), told=told).announce("", "Hello.")
    assert told.said == ["ready"]


async def test_an_engine_that_does_not_answer_at_start_says_it_is_in_trouble_then_ready() -> None:
    told = Told()
    with stamina.set_testing(True, attempts=2):
        await engine(healthy_after(503, 200, 200), told=told).announce("/health", "Hello.")
    assert told.said == ["failed", "ready"]


async def test_an_engine_not_answering_yet_names_the_health_route_it_asked() -> None:
    told = Told()
    with stamina.set_testing(True, attempts=2):
        await engine(healthy_after(503, 200, 200), told=told).announce("/health", "Hello.")
    assert told.failures == [(NOT_ANSWERING_YET, "/health")]


async def test_an_engine_whose_server_answers_but_cannot_speak_is_not_ready_until_it_speaks() -> None:
    told = Told()
    with stamina.set_testing(True, attempts=2):
        await engine(healthy_after(200, 500, 200, 200), told=told).announce("/health", "Hello.")
    assert told.said == ["failed", "ready"]


async def test_a_request_that_fails_says_the_engine_failed_and_the_next_that_succeeds_says_ready() -> None:
    told = Told()
    speech = engine(httpx.MockTransport(failing), told=told)
    _ = await speech.whole("Hello.")
    working = replace(speech, client=client_of(httpx.MockTransport(answering_wav)))
    _ = await working.whole("Hello.")
    assert told.said == ["failed", "ready"]


async def test_a_streamed_failure_and_success_are_told_like_a_whole_one() -> None:
    told = Told()
    refused = engine(httpx.MockTransport(failing), told=told)
    _ = await streamed(refused)
    _ = await streamed(replace(refused, client=client_of(streaming(SAMPLES))))
    assert told.said == ["failed", "ready"]


async def test_the_openai_compatible_client_is_a_synthesis() -> None:
    synthesis: Synthesis = engine(httpx.MockTransport(answering_wav))
    assert await synthesis.whole("Hello.") == SAMPLES


ANSWERING = httpx.MockTransport(answering_wav)
SPEECH = engine(ANSWERING)


async def test_the_fingerprint_names_the_adapter_so_another_engine_never_shares_its_clips() -> None:
    assert SPEECH.fingerprint.startswith("openai-compatible ")


async def test_another_model_changes_the_fingerprint() -> None:
    assert replace(SPEECH, model="other").fingerprint != SPEECH.fingerprint


async def test_another_voice_changes_the_fingerprint() -> None:
    assert replace(SPEECH, voice="en_male").fingerprint != SPEECH.fingerprint


async def test_another_gain_changes_the_fingerprint() -> None:
    assert replace(SPEECH, gain=2.0).fingerprint != SPEECH.fingerprint


async def test_another_post_processing_changes_the_fingerprint() -> None:
    assert replace(SPEECH, post_processing=Processing(fingerprint="faster")).fingerprint != SPEECH.fingerprint


async def test_another_rate_changes_the_fingerprint() -> None:
    assert replace(SPEECH, rate=24000).fingerprint != SPEECH.fingerprint


async def test_the_server_reached_leaves_the_fingerprint_alone() -> None:
    assert engine(httpx.MockTransport(refusing)).fingerprint == SPEECH.fingerprint


async def test_the_engine_describes_itself_to_the_telemetry() -> None:
    assert SPEECH.attributes == {
        "aican.speech.model": "mistralai/Voxtral-4B-TTS-2603",
        "aican.speech.voice": "fr_female",
        "aican.speech.pace": "atempo",
    }


async def test_a_cache_of_the_engine_is_named_and_keyed_by_its_fingerprint() -> None:
    clips = Clips()
    _ = engine(httpx.MockTransport(answering_wav), clips=clips).cache("acknowledgements")
    assert [(kept.name, kept.key) for kept in clips.kept] == [("acknowledgements", SPEECH.fingerprint)]


async def test_a_cache_of_the_engine_voices_through_it() -> None:
    assert await engine(httpx.MockTransport(answering_wav)).cache("acknowledgements")("Hello.") == SAMPLES


async def test_a_sentence_the_engine_cannot_voice_gives_its_cache_nothing() -> None:
    assert await engine(httpx.MockTransport(failing)).cache("announcements")("Hello.") is None
