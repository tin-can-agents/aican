import json
from pathlib import Path
from typing import Final

import httpx2
import pytest
from aican_tool_description_openapi.implementation.document.link import LinkedDocument, Unread

pytestmark = pytest.mark.anyio

LINK: Final = "https://api.example.org/weather.json"
DOCUMENT: Final = {"openapi": "3.1.0"}


def answering(response: httpx2.Response) -> LinkedDocument:
    return LinkedDocument(timeout=1.0, largest=100, transport=httpx2.MockTransport(lambda _request: response))


def redirecting(location: str) -> LinkedDocument:
    def answer(request: httpx2.Request) -> httpx2.Response:
        moved = httpx2.Response(301, headers={"Location": location})
        return moved if str(request.url) == LINK else httpx2.Response(200, json=DOCUMENT)

    return LinkedDocument(timeout=1.0, transport=httpx2.MockTransport(answer))


def reason_of(content: object) -> str:
    return content.reason if isinstance(content, Unread) else ""


async def test_a_linked_description_is_read() -> None:
    assert await answering(httpx2.Response(200, json=DOCUMENT)).document(LINK) == DOCUMENT


async def test_a_local_description_is_read(tmp_path: Path) -> None:
    path = tmp_path / "weather.json"
    _ = path.write_text(json.dumps(DOCUMENT), encoding="utf-8")
    assert await LinkedDocument(timeout=1.0).document(str(path)) == DOCUMENT


async def test_a_description_moved_within_https_is_followed() -> None:
    assert await redirecting("https://elsewhere.example.org/weather.json").document(LINK) == DOCUMENT


async def test_a_description_moved_out_of_https_is_not_read() -> None:
    assert await redirecting("http://api.example.org/plain.json").document(LINK) == Unread(
        reason=f"{LINK}: redirected outside https, to http://api.example.org/plain.json"
    )


async def test_a_link_that_answers_an_error_is_not_read() -> None:
    assert "404" in reason_of(await answering(httpx2.Response(404)).content(LINK))


async def test_a_link_too_large_is_not_read() -> None:
    content = await answering(httpx2.Response(200, content=b"x" * 101)).content(LINK)
    assert content == Unread(reason=f"{LINK}: larger than 100 bytes")


@pytest.mark.parametrize(("size", "reason"), [(100, ""), (101, "larger than 100 bytes")])
async def test_a_file_too_large_is_not_read(tmp_path: Path, size: int, reason: str) -> None:
    path = tmp_path / "weather.json"
    _ = path.write_bytes(b"x" * size)
    content = await LinkedDocument(timeout=1.0, largest=100).content(str(path))
    assert reason_of(content).removeprefix(f"{path}: ") == reason


async def test_a_file_that_is_not_there_is_not_read(tmp_path: Path) -> None:
    content = await LinkedDocument(timeout=1.0).document(str(tmp_path / "missing.json"))
    assert "No such file" in reason_of(content)


async def test_a_description_that_is_not_json_is_not_read() -> None:
    content = await answering(httpx2.Response(200, content=b"openapi: 3.1.0")).document(LINK)
    assert reason_of(content).startswith(f"{LINK} is not JSON: ")
