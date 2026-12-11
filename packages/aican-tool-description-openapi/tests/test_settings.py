import pytest
from aican_tool_description_openapi.domain.service import Operation, Secret, Service
from aican_tool_description_openapi.settings import OpenapiService, operation_of, service_of
from pydantic import ValidationError

ADDRESS = "https://api.example.org/v1"
DECLARED: dict[str, object] = {
    "description": "https://api.example.org/openapi.json",
    "address": f"{ADDRESS}/",
    "operations": ["GET /forecast/{city}"],
}


def test_a_service_is_declared_by_its_description_its_address_and_its_operations() -> None:
    assert service_of({"openapi": DECLARED}) == Service(
        description="https://api.example.org/openapi.json",
        address=ADDRESS,
        operations=(Operation(method="GET", path="/forecast/{city}"),),
        secret=None,
    )


def test_a_service_names_the_variable_that_holds_its_secret() -> None:
    service = service_of({"openapi": {**DECLARED, "secret": {"scheme": "Key", "variable": "WEATHER_KEY"}}})
    assert service is not None
    assert service.secret == Secret(scheme="Key", variable="WEATHER_KEY")


def test_a_tool_without_a_web_service_declares_none() -> None:
    assert service_of({"mcp": {"command": "chrono"}}) is None


@pytest.mark.parametrize(
    "address", ["https://api.example.org", "http://localhost:8123", "http://127.0.0.1", "http://[::1]:80/api"]
)
def test_a_service_is_reached_in_https_or_on_this_machine(address: str) -> None:
    assert OpenapiService.model_validate({**DECLARED, "address": address}).address == address


@pytest.mark.parametrize(
    "refused",
    [
        {"address": "http://api.example.org"},
        {"address": "https://"},
        {"address": "ftp://localhost"},
        {"address": "https://me:secret@api.example.org"},
        {"address": "https://api.example.org?key=secret"},
        {"address": "https://api.example.org#top"},
        {"description": "http://api.example.org/openapi.json"},
        {"description": "weather.json"},
        {"operations": []},
        {"operations": ["/forecast"]},
        {"operations": ["FETCH /forecast"]},
        {"operations": ["GET forecast"]},
        {"secret": {"scheme": "Key", "variable": "s3cr3t-with-dashes"}},
        {"secret": {"scheme": "Key", "value": "s3cr3t"}},
        {"key": "s3cr3t"},
    ],
)
def test_any_other_service_is_refused(refused: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _ = OpenapiService.model_validate({**DECLARED, **refused})


def test_an_operation_is_read_from_its_method_and_its_path() -> None:
    assert operation_of("POST /alerts") == Operation(method="POST", path="/alerts")
