import hmac
import logging
import secrets
import socket
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import anyio
import uvicorn
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable, Coroutine

    from aican_assistant_acp.implementation.acp.voice import VoiceServer

LOOPBACK: Final = "127.0.0.1"
PATH: Final = "/mcp"
AUTHORIZATION: Final = "Authorization"
CLIENT: Final = "agent"
GRACE: Final = 1

type Asgi = Callable[..., Coroutine[object, object, None]]

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Endpoint:
    url: str
    token: str

    @property
    def authorization(self) -> str:
        return f"Bearer {self.token}"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Token:
    expected: str

    async def verify_token(self, token: str) -> AccessToken | None:
        if hmac.compare_digest(token.encode(), self.expected.encode()):
            return AccessToken(token=token, client_id=CLIENT, scopes=[])
        logger.warning("a request to the bridge's own tools carried a wrong token and was refused")
        return None


def drawn_token() -> str:
    return secrets.token_urlsafe()


def application(server: VoiceServer, origin: str, token: str) -> Asgi:
    return server.streamable_http_app(
        streamable_http_path=PATH,
        json_response=True,
        stateless_http=True,
        host=LOOPBACK,
        auth=AuthSettings(issuer_url=AnyHttpUrl(origin), resource_server_url=None),
        token_verifier=_Token(expected=token),
    )


def _listening() -> socket.socket:
    listening = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listening.bind((LOOPBACK, 0))
    listening.listen()
    return listening


async def _serve(web: uvicorn.Server, listening: socket.socket) -> None:
    with anyio.CancelScope(shield=True):
        await web.serve(sockets=[listening])
    logger.info("the bridge's own tools are no longer served over HTTP")


@asynccontextmanager
async def served_over_http(server: VoiceServer) -> AsyncGenerator[Endpoint]:
    listening = _listening()
    origin = f"http://{LOOPBACK}:{listening.getsockname()[1]}"
    endpoint = Endpoint(url=f"{origin}{PATH}", token=drawn_token())
    config = uvicorn.Config(
        application(server, origin, endpoint.token),
        log_config=None,
        access_log=False,
        timeout_graceful_shutdown=GRACE,
    )
    web = uvicorn.Server(config)
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(_serve, web, listening)
        logger.info("the bridge's own tools are served to the agent at %s", endpoint.url)
        try:
            yield endpoint
        finally:
            web.should_exit = True
