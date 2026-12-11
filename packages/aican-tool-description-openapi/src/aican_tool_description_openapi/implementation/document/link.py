import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final, cast
from urllib.parse import urlsplit

import httpx2

SECURE: Final = "https"
LARGEST_DOCUMENT: Final = 8 << 20


@dataclass(frozen=True, slots=True, kw_only=True)
class Unread:
    reason: str


class DocumentTooLargeError(ValueError):
    def __init__(self, largest: int) -> None:
        super().__init__(f"larger than {largest} bytes")


class InsecureRedirectError(ValueError):
    def __init__(self, url: httpx2.URL) -> None:
        super().__init__(f"redirected outside https, to {url}")


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkedDocument:
    timeout: float
    largest: int = LARGEST_DOCUMENT
    transport: httpx2.AsyncBaseTransport | None = None

    async def _fetched(self, url: str) -> bytes:
        async with (
            httpx2.AsyncClient(timeout=self.timeout, follow_redirects=True, transport=self.transport) as client,
            client.stream("GET", url) as response,
        ):
            if response.url.scheme != SECURE:
                raise InsecureRedirectError(response.url)
            _ = response.raise_for_status()
            content = bytearray()
            async for chunk in response.aiter_bytes():
                content += chunk
                if len(content) > self.largest:
                    raise DocumentTooLargeError(self.largest)
            return bytes(content)

    def _local(self, path: str) -> bytes:
        with Path(path).expanduser().open("rb") as file:
            content = file.read(self.largest + 1)
        if len(content) > self.largest:
            raise DocumentTooLargeError(self.largest)
        return content

    async def content(self, link: str, /) -> bytes | Unread:
        try:
            return await self._fetched(link) if urlsplit(link).scheme == SECURE else self._local(link)
        except (OSError, ValueError, httpx2.HTTPError) as error:
            return Unread(reason=f"{link}: {error}")

    async def document(self, link: str, /) -> object:
        content = await self.content(link)
        if isinstance(content, Unread):
            return content
        try:
            return cast("object", json.loads(content))
        except ValueError as error:
            return Unread(reason=f"{link} is not JSON: {error}")
