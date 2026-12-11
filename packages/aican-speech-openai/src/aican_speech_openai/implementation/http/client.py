from typing import Final, Protocol

import httpx

HEALTH_TIMEOUT: Final = 2.0


class Connect(Protocol):
    def __call__(self, url: str, /, *, timeout: float, connect_timeout: float) -> httpx.AsyncClient: ...


def client(url: str, /, *, timeout: float, connect_timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=url, timeout=httpx.Timeout(timeout, connect=connect_timeout))


async def health_answers(client: httpx.AsyncClient, health: str) -> bool:
    if not health:
        return True
    try:
        response = await client.get(health, timeout=HEALTH_TIMEOUT)
    except httpx.HTTPError:
        return False
    return response.is_success
