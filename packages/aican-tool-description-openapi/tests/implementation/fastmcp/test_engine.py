from dataclasses import dataclass, field
from typing import Final

import httpx2
import pytest
from aican_tool_description.commands import NO_HINTS, Command, Hints, Json
from aican_tool_description_openapi.domain.document import Header, Offered
from aican_tool_description_openapi.implementation.fastmcp.engine import described, listed, server_of
from fastmcp import Client
from fastmcp.exceptions import ToolError
from fastmcp.utilities.openapi import HTTPRoute

pytestmark = pytest.mark.anyio

ADDRESS: Final = "https://api.example.org/v1"
DOCUMENT: Final[dict[str, object]] = {
    "openapi": "3.1.0",
    "info": {"title": "Weather", "version": "1"},
    "paths": {
        "/forecast/{city}": {
            "get": {
                "operationId": "get_forecast_city",
                "summary": "Forecast",
                "description": "The weather to come.",
                "parameters": [{"name": "city", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/alerts": {"post": {"operationId": "post_alerts", "responses": {"200": {"description": "ok"}}}},
    },
}
KEYED: Final = Offered(document=DOCUMENT, address=ADDRESS, header=Header(name="X-Key", prefix=""))
ACTION: Final[dict[str, Json]] = {"command": "aican-serve-openapi", "args": ["--address", ADDRESS]}


async def test_an_operation_becomes_a_command_its_server_runs() -> None:
    assert await listed(KEYED, ACTION) == (
        Command(
            name="get_forecast_city",
            title="Forecast",
            description="The weather to come.",
            parameters={"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
            hints=Hints(read_only=True, destructive=None, idempotent=None, open_world=None),
            action={**ACTION, "kind": "mcp-tool", "name": "get_forecast_city"},
        ),
        Command(
            name="post_alerts",
            title="post alerts",
            description="Executes POST /alerts",
            parameters={"type": "object", "properties": {}, "required": []},
            hints=NO_HINTS,
            action={**ACTION, "kind": "mcp-tool", "name": "post_alerts"},
        ),
    )


async def test_a_description_that_cannot_be_served_says_why() -> None:
    broken: dict[str, object] = {"openapi": "3.1.0", "paths": {"/a": {"get": {"parameters": 1}}}}
    said = await listed(Offered(document=broken, address=ADDRESS, header=None), ACTION)
    assert str(said).startswith("its description cannot be served: ")


@dataclass(slots=True)
class Web:
    response: httpx2.Response
    asked: list[tuple[str, str, str | None]] = field(default_factory=list[tuple[str, str, str | None]])

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append((request.method, str(request.url), request.headers.get("X-Key")))
        return self.response


async def called(web: Web, name: str, **arguments: str) -> str:
    async with Client(server_of(KEYED, "s3", httpx2.MockTransport(web))) as client:
        result = await client.call_tool(name, arguments)
        return "".join(each.text for each in result.content if each.type == "text")


async def test_an_operation_is_called_at_the_address_with_the_secret_in_its_header() -> None:
    web = Web(httpx2.Response(200, json={"sun": True}))
    answer = await called(web, "get_forecast_city", city="Lyon")
    assert (answer, web.asked) == ('{"sun":true}', [("GET", f"{ADDRESS}/forecast/Lyon", "s3")])


async def test_a_redirection_is_not_followed() -> None:
    web = Web(httpx2.Response(302, headers={"Location": "https://elsewhere.example.org/"}))
    with pytest.raises(ToolError):
        _ = await called(web, "post_alerts")
    assert [url for _, url, _ in web.asked] == [f"{ADDRESS}/alerts"]


@pytest.mark.parametrize("city", ["..", "../../admin", "%2e%2e"])
async def test_an_argument_never_leaves_the_path_of_its_operation(city: str) -> None:
    web = Web(httpx2.Response(200))
    with pytest.raises(ToolError):
        _ = await called(web, "get_forecast_city", city=city)
    assert web.asked == []


async def test_an_argument_that_looks_like_an_address_stays_in_the_path() -> None:
    web = Web(httpx2.Response(200, json={}))
    _ = await called(web, "get_forecast_city", city="a/b?c=1@evil")
    assert web.asked == [("GET", f"{ADDRESS}/forecast/a%2Fb%3Fc%3D1%40evil", "s3")]


def test_what_is_no_tool_is_left_as_it_is() -> None:
    assert described(HTTPRoute(path="/alerts", method="POST"), object()) is None
