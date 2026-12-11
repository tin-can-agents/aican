import http.client
import json
import signal
import sys
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Final, cast
from urllib.parse import urlsplit

import anyio
import pytest
from aican_assistant.ports import AgentMessageChunk
from aican_assistant_acp.implementation.acp.loopback import Asgi, application, drawn_token, served_over_http
from aican_assistant_acp.implementation.acp.voice import Voice, VoiceServer, voice_server
from aican_testing.assistant_conformance import WORDS, Session, bridge_of

pytestmark = pytest.mark.anyio

type Message = dict[str, object]

ORIGIN: Final = "http://127.0.0.1:8000"
GRANTED: Final = "granted"
LOOPBACK_HOST: Final = "127.0.0.1:8000"
OK: Final = 200
UNAUTHORIZED: Final = 401
INITIALIZE: Final[Message] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "agent", "version": "1"}},
}
LISTED: Final[Message] = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}


async def ignored(_chunk: AgentMessageChunk) -> None:
    await anyio.lowlevel.checkpoint()


def announced() -> bool:
    return False


def server_of() -> VoiceServer:
    return voice_server(Voice(bridge=bridge_of(Session()), spoke=ignored, meta={}, unannounced=announced), "voice")


@dataclass(slots=True, kw_only=True)
class Answer:
    status: int = 0
    body: bytes = b""


@dataclass(slots=True, kw_only=True)
class Exchange:
    asked: list[Message]
    answer: Answer = field(default_factory=Answer)

    async def receive(self) -> Message:
        await anyio.lowlevel.checkpoint()
        return self.asked.pop(0) if self.asked else {"type": "http.disconnect"}

    async def send(self, message: Message) -> None:
        await anyio.lowlevel.checkpoint()
        if message["type"] == "http.response.start":
            self.answer.status = cast("int", message["status"])
        if message["type"] == "http.response.body":
            self.answer.body += cast("bytes", message.get("body", b""))


def scope_of(host: str, authorization: str) -> Message:
    headers = {
        "host": host,
        "content-type": "application/json",
        "accept": "application/json, text/event-stream",
        "mcp-protocol-version": "2025-06-18",
        "authorization": authorization,
    }
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/mcp",
        "raw_path": b"/mcp",
        "query_string": b"",
        "root_path": "",
        "headers": [(name.encode(), value.encode()) for name, value in headers.items() if value],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8000),
    }


@asynccontextmanager
async def started(app: Asgi) -> AsyncGenerator[None]:
    events, received = anyio.create_memory_object_stream[Message](2)
    ready = anyio.Event()

    async def send(message: Message) -> None:
        await anyio.lowlevel.checkpoint()
        if message["type"] == "lifespan.startup.complete":
            ready.set()

    async with events, received, anyio.create_task_group() as tasks:
        _ = tasks.start_soon(app, {"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}, received.receive, send)
        await events.send({"type": "lifespan.startup"})
        await ready.wait()
        yield
        await events.send({"type": "lifespan.shutdown"})


async def asked(request: Mapping[str, object], authorization: str, host: str = LOOPBACK_HOST) -> Answer:
    app = application(server_of(), ORIGIN, GRANTED)
    async with started(app):
        exchange = Exchange(asked=[{"type": "http.request", "body": json.dumps(request).encode(), "more_body": False}])
        await app(scope_of(host, authorization), exchange.receive, exchange.send)
    return exchange.answer


def result_of(answer: Answer) -> Mapping[str, object]:
    return cast("Mapping[str, Mapping[str, object]]", json.loads(answer.body))["result"]


async def test_a_request_with_the_token_of_the_session_is_served() -> None:
    answer = await asked(LISTED, f"Bearer {GRANTED}")
    assert answer.status == OK


async def test_a_request_with_another_token_is_refused() -> None:
    answer = await asked(LISTED, "Bearer forged")
    assert answer.status == UNAUTHORIZED


async def test_a_request_without_a_token_is_refused() -> None:
    answer = await asked(LISTED, "")
    assert answer.status == UNAUTHORIZED


async def test_a_request_for_another_host_is_refused() -> None:
    answer = await asked(LISTED, f"Bearer {GRANTED}", host="elsewhere.example:8000")
    assert answer.status != OK


async def test_the_agent_gets_the_voice_instructions_when_it_initializes() -> None:
    answer = await asked(INITIALIZE, f"Bearer {GRANTED}")
    assert result_of(answer)["instructions"] == WORDS.instructions


async def test_the_agent_lists_the_tools_of_the_bridge() -> None:
    answer = await asked(LISTED, f"Bearer {GRANTED}")
    tools = cast("list[Mapping[str, object]]", result_of(answer)["tools"])
    assert [tool["name"] for tool in tools] == [
        "reply",
        "end_session",
        "board",
        "play",
        "stop_clip",
        "listen",
        "control_listening",
    ]


def test_each_session_draws_a_token_of_its_own() -> None:
    assert drawn_token() != drawn_token()


def status_of(url: str, authorization: str) -> int:
    split = urlsplit(url)
    connection = http.client.HTTPConnection(split.hostname or "", split.port, timeout=10)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
        "Authorization": authorization,
    }
    try:
        connection.request("POST", split.path, json.dumps(LISTED), headers)
        return connection.getresponse().status
    finally:
        connection.close()


def refused_once_stopped(url: str) -> bool:
    try:
        _ = status_of(url, "")
    except ConnectionRefusedError:
        return True
    return False


async def test_the_server_listens_on_the_loopback_address_refuses_a_forged_token_and_stops_cleanly() -> None:
    async with served_over_http(server_of()) as endpoint:
        granted = await anyio.to_thread.run_sync(status_of, endpoint.url, endpoint.authorization)
        forged = await anyio.to_thread.run_sync(status_of, endpoint.url, "Bearer forged")
    stopped = await anyio.to_thread.run_sync(refused_once_stopped, endpoint.url)
    assert (urlsplit(endpoint.url).hostname, granted, forged, stopped) == ("127.0.0.1", OK, UNAUTHORIZED, True)


SERVING_UNTIL_TERMINATED: Final = """
import http.client, logging, signal
from urllib.parse import urlsplit
import anyio
from aican_assistant_acp.implementation.acp.loopback import served_over_http
from aican_assistant_acp.implementation.acp.voice import Voice, voice_server
from aican_testing.assistant_conformance import Session, bridge_of

async def ignored(_chunk):
    await anyio.lowlevel.checkpoint()

def announced():
    return False

def reached(url):
    split = urlsplit(url)
    connection = http.client.HTTPConnection(split.hostname, split.port, timeout=10)
    connection.request("GET", split.path)
    connection.getresponse().read()
    connection.close()

async def ending(scope, *, task_status):
    with anyio.open_signal_receiver(signal.SIGTERM) as terminations:
        task_status.started()
        async for _ in terminations:
            logging.info("termination asked")
            scope.cancel()
            return

async def main():
    server = voice_server(Voice(bridge=bridge_of(Session()), spoke=ignored, meta={}, unannounced=announced), "voice")
    async with anyio.create_task_group() as tasks:
        await tasks.start(ending, tasks.cancel_scope)
        async with served_over_http(server) as endpoint:
            await anyio.to_thread.run_sync(reached, endpoint.url)
            print("serving", flush=True)
            await anyio.sleep_forever()

logging.basicConfig(level=logging.INFO, format="%(message)s")
anyio.run(main)
"""
ENDED: Final = "termination asked"
UNSERVED: Final = "the bridge's own tools are no longer served over HTTP"


async def terminated_while_serving_over_http() -> tuple[int | None, list[str]]:
    async with await anyio.open_process([sys.executable, "-c", SERVING_UNTIL_TERMINATED]) as process:
        assert process.stdout is not None
        assert process.stderr is not None
        _ = await process.stdout.receive()
        process.send_signal(signal.SIGTERM)
        logged = b"".join([chunk async for chunk in process.stderr]).decode()
        status = await process.wait()
    return status, [line for line in logged.splitlines() if line in {ENDED, UNSERVED}]


async def test_a_termination_while_the_tools_are_served_over_http_is_left_to_the_program_and_ends_the_server() -> None:
    with anyio.fail_after(30.0):
        terminated = await terminated_while_serving_over_http()
    assert terminated == (0, [ENDED, UNSERVED])
