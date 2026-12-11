import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import anyio
import pytest
from aican_tool_description_openapi.commands.serve import main, secret_of, service_asked
from aican_tool_description_openapi.domain.service import Operation, Secret, Service, arguments_of
from fastmcp import FastMCP

ADDRESS: Final = "https://api.example.org"
DOCUMENT: Final[dict[str, object]] = {
    "openapi": "3.1.0",
    "info": {"title": "Weather", "version": "1"},
    "servers": [{"url": ADDRESS}],
    "paths": {"/users": {"get": {}}, "/alerts": {"post": {"responses": {"200": {"description": "ok"}}}}},
}
ALERT: Final = Operation(method="POST", path="/alerts")
SERVE: Final = Path(sys.executable).with_name("aican-serve-openapi")
HANDSHAKE: Final = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "aican", "version": "0"}},
}


def service(description: str, *operations: Operation, secret: Secret | None = None) -> Service:
    return Service(description=description, address=ADDRESS, operations=operations, secret=secret)


@pytest.mark.parametrize("secret", [None, Secret(scheme="Key", variable="WEATHER_KEY")])
def test_a_service_is_served_as_it_was_declared(secret: Secret | None) -> None:
    asked = service("/a.json", ALERT, Operation(method="GET", path="/a/{b}"), secret=secret)
    assert service_asked(list(arguments_of(asked))) == asked


def test_the_secret_is_read_from_its_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEATHER_KEY", "s3")
    assert secret_of(service("/a.json", ALERT, secret=Secret(scheme="Key", variable="WEATHER_KEY"))) == "s3"


def test_a_service_without_a_secret_reads_none() -> None:
    assert secret_of(service("/a.json", ALERT)) is None


def test_a_secret_that_is_not_set_stops_the_server() -> None:
    with pytest.raises(SystemExit, match="the variable WEATHER_KEY_NOT_SET is not set"):
        _ = secret_of(service("/a.json", ALERT, secret=Secret(scheme="Key", variable="WEATHER_KEY_NOT_SET")))


async def ran(asked: Service, home: Path) -> tuple[str, str]:
    environment = {"PATH": os.environ["PATH"], "HOME": str(home)}
    written = f"{json.dumps(HANDSHAKE)}\n".encode()
    done = await anyio.run_process(
        [str(SERVE), *arguments_of(asked)], input=written, check=False, cwd=home, env=environment
    )
    return done.stdout.decode(), done.stderr.decode()


def described(home: Path) -> str:
    path = home / "weather.json"
    _ = path.write_text(json.dumps(DOCUMENT), encoding="utf-8")
    return str(path)


@pytest.mark.anyio
async def test_the_service_is_served_over_mcp_without_a_word_in_the_log(tmp_path: Path) -> None:
    answered, logged = await ran(service(described(tmp_path), ALERT), tmp_path)
    assert ([json.loads(line)["id"] for line in answered.splitlines()], logged) == ([1], "")


@dataclass(slots=True)
class Served:
    names: list[str] = field(default_factory=list[str])

    async def __call__(self, server: FastMCP[None], /) -> None:
        self.names.extend(tool.name for tool in await server.list_tools())


def run(asked: Service) -> list[str]:
    served = Served()
    main(list(arguments_of(asked)), run=served)
    return served.names


def test_only_the_operations_declared_are_served(tmp_path: Path) -> None:
    assert run(service(described(tmp_path), ALERT)) == ["post_alerts"]


def test_a_description_that_cannot_be_read_stops_the_server(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="No such file"):
        _ = run(service(str(tmp_path / "missing.json"), ALERT))


def test_an_operation_the_service_lacks_stops_the_server(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="its description has no operation GET /alerts"):
        _ = run(service(described(tmp_path), Operation(method="GET", path="/alerts")))
