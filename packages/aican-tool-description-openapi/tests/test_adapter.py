import json
import sys
from pathlib import Path
from typing import Final

import pytest
from aican_kernel.adapter import Section
from aican_testing.conformance import AdapterConformance, Settled, context, said_nothing
from aican_testing.tool_description_conformance import BRICK, ToolDescriptionConformance
from aican_tool_description.commands import Listed, Listing, Unlisted
from aican_tool_description.discovery import tool_description_adapter
from aican_tool_description.ports import Misdeclared
from aican_tool_description.tools import Presented, Publications, ServedByTheBridge, Tool, Unreadable
from aican_tool_description_openapi.adapter import OpenapiToolDescriptionAdapter

ADAPTER: Final = OpenapiToolDescriptionAdapter()
ADDRESS: Final = "https://api.example.org"
SECRET: Final = {"scheme": "Key", "variable": "WEATHER_KEY"}
DOCUMENT: Final[dict[str, object]] = {
    "openapi": "3.1.0",
    "info": {"title": "Weather", "version": "1"},
    "servers": [{"url": ADDRESS}],
    "paths": {"/alerts": {"post": {"responses": {"200": {"description": "ok"}}}}},
    "components": {"securitySchemes": {"Key": {"type": "apiKey", "in": "header", "name": "X-Key"}}},
}


class TestTheOpenapiToolDescriptionConforms(ToolDescriptionConformance, AdapterConformance):
    @pytest.fixture
    def tool_description_adapter(self) -> OpenapiToolDescriptionAdapter:
        return OpenapiToolDescriptionAdapter()

    @pytest.fixture
    def tool_description_section(self) -> Section:
        return {"timeout": 5.0}

    @pytest.fixture
    def adapter(self, tool_description_adapter: OpenapiToolDescriptionAdapter) -> OpenapiToolDescriptionAdapter:
        return tool_description_adapter

    @pytest.fixture
    def section(self, tool_description_section: Section) -> Section:
        return tool_description_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


def weather(description: str, *operations: str) -> Tool:
    declared = {"description": description, "address": ADDRESS, "operations": list(operations), "secret": SECRET}
    return Tool(alias="weather", command=None, declared={"openapi": declared})


ALERTING: Final = weather("/weather.json", "POST /alerts")


def written(home: Path, document: dict[str, object]) -> str:
    path = home / "weather.json"
    _ = path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


async def listing_of(tool: Tool) -> Listing:
    async with ADAPTER.opened({}, context(BRICK, {})) as description:
        return await description.commands(tool)


async def published_by(tool: Tool) -> Publications | Unreadable:
    async with ADAPTER.opened({}, context(BRICK, {})) as description:
        return await description.publications(tool)


def test_the_adapter_is_found_by_the_name_openapi() -> None:
    assert isinstance(tool_description_adapter("openapi"), OpenapiToolDescriptionAdapter)


def test_it_is_available_everywhere() -> None:
    assert ADAPTER.available()


def test_a_setting_that_does_not_exist_is_told_with_its_key() -> None:
    assert [each.detail for each in ADAPTER.problems({"volume": 1})] == ["volume"]


def test_what_a_tool_declares_is_kept_without_what_it_leaves_out() -> None:
    declared = {"description": "/weather.json", "address": f"{ADDRESS}/", "operations": ["POST /alerts"]}
    assert ADAPTER.declared({"openapi": declared}) == {"openapi": {**declared, "address": ADDRESS}}


def test_a_service_without_its_operations_is_misdeclared() -> None:
    answer = ADAPTER.declared({"openapi": {"description": "/weather.json", "address": ADDRESS}})
    assert isinstance(answer, Misdeclared)
    assert [each.detail for each in answer.problems] == ["openapi.operations"]


def test_a_tool_is_presented_by_the_service_it_is() -> None:
    assert ADAPTER.presented(ALERTING) == Presented(
        ways=(
            (
                f"the web service {ADDRESS}, described by /weather.json, to call only POST /alerts, "
                "with the secret of WEATHER_KEY"
            ),
        ),
        drawing=None,
    )


def test_a_tool_is_served_by_the_bridge_which_holds_its_secret() -> None:
    assert ADAPTER.access(ALERTING) == ServedByTheBridge(variables=("WEATHER_KEY",))


@pytest.mark.anyio
async def test_the_operations_declared_are_the_commands_of_the_tool(tmp_path: Path) -> None:
    link = written(tmp_path, DOCUMENT)
    listing = await listing_of(weather(link, "POST /alerts"))
    assert isinstance(listing, Listed)
    assert [command.action for command in listing.commands] == [
        {
            "kind": "mcp-tool",
            "name": "post_alerts",
            "command": str(Path(sys.executable).with_name("aican-serve-openapi")),
            "args": [
                "--description",
                link,
                "--address",
                ADDRESS,
                "--operation",
                "POST /alerts",
                "--scheme",
                "Key",
                "--variable",
                "WEATHER_KEY",
            ],
            "environment": ["WEATHER_KEY"],
        }
    ]


@pytest.mark.anyio
async def test_an_operation_the_service_lacks_lists_nothing(tmp_path: Path) -> None:
    listing = await listing_of(weather(written(tmp_path, DOCUMENT), "GET /alerts"))
    assert listing == Unlisted(
        source="openapi", reason="its description has no operation GET /alerts; it has POST /alerts"
    )


@pytest.mark.anyio
async def test_a_description_that_cannot_be_read_lists_nothing(tmp_path: Path) -> None:
    listing = await listing_of(weather(str(tmp_path / "missing.json"), "POST /alerts"))
    assert isinstance(listing, Unlisted)
    assert "No such file" in listing.reason


@pytest.mark.anyio
async def test_a_description_that_cannot_be_served_lists_nothing(tmp_path: Path) -> None:
    broken = {**DOCUMENT, "paths": {"/alerts": {"post": {"parameters": 1}}}}
    listing = await listing_of(weather(written(tmp_path, broken), "POST /alerts"))
    assert isinstance(listing, Unlisted)
    assert listing.reason.startswith("its description cannot be served: ")


@pytest.mark.anyio
async def test_the_description_is_what_the_tool_publishes(tmp_path: Path) -> None:
    published = await published_by(weather(written(tmp_path, DOCUMENT), "POST /alerts"))
    assert published == Publications(programs={}, documents={"openapi": (json.dumps(DOCUMENT).encode(),)})


@pytest.mark.anyio
async def test_a_description_that_cannot_be_read_is_told(tmp_path: Path) -> None:
    assert isinstance(await published_by(weather(str(tmp_path / "missing.json"), "POST /alerts")), Unreadable)
