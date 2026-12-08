import httpx
import pytest
from aican_speech_openai.implementation.http.client import client, health_answers

pytestmark = pytest.mark.anyio


def client_of(handler: httpx.MockTransport) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=handler, base_url="http://speech")


def healthy(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200 if request.url.path == "/health" else 404)


REFUSED = "connection refused"


def refusing(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(REFUSED, request=request)


def answering_on(path: str) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(200 if request.url.path == path else 404))


async def test_the_health_answers_for_any_client_of_the_speech_server() -> None:
    assert await health_answers(client_of(httpx.MockTransport(healthy)), "/health")


async def test_the_health_does_not_answer_for_an_unreachable_speech_server() -> None:
    assert not await health_answers(client_of(httpx.MockTransport(refusing)), "/health")


async def test_a_server_without_a_health_route_is_taken_as_ready() -> None:
    assert await health_answers(client_of(httpx.MockTransport(refusing)), "")


async def test_the_health_route_can_be_set_for_another_engine() -> None:
    assert await health_answers(client_of(answering_on("/v1/models")), "/v1/models")


async def test_a_client_speaks_to_the_url_given_with_its_timeouts() -> None:
    async with client("http://speech:8123", timeout=30.0, connect_timeout=2.0) as http:
        assert (str(http.base_url), http.timeout.read, http.timeout.connect) == ("http://speech:8123", 30.0, 2.0)
