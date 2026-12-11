from dataclasses import replace
from typing import Final

from aican_tool_description_openapi.domain.service import (
    Operation,
    Secret,
    Service,
    arguments_of,
    presented,
    said,
    variables_of,
)

FORECAST: Final = Operation(method="GET", path="/forecast/{city}")
SERVICE: Final = Service(
    description="/weather.json",
    address="https://api.example.org/v1",
    operations=(FORECAST, Operation(method="POST", path="/alerts")),
    secret=Secret(scheme="Key", variable="WEATHER_KEY"),
)
OPEN: Final = replace(SERVICE, secret=None)


def test_an_operation_is_said_by_its_method_and_its_path() -> None:
    assert said(FORECAST) == "GET /forecast/{city}"


def test_a_service_is_served_from_its_declaration_with_the_name_of_its_variable_only() -> None:
    assert arguments_of(SERVICE) == (
        "--description",
        "/weather.json",
        "--address",
        "https://api.example.org/v1",
        "--operation",
        "GET /forecast/{city}",
        "--operation",
        "POST /alerts",
        "--scheme",
        "Key",
        "--variable",
        "WEATHER_KEY",
    )


def test_a_service_without_a_secret_names_no_variable() -> None:
    assert arguments_of(OPEN)[-2:] == ("--operation", "POST /alerts")


def test_the_variables_of_a_service_are_those_of_its_secret() -> None:
    assert (variables_of(SERVICE), variables_of(OPEN)) == (("WEATHER_KEY",), ())


def test_a_service_is_presented_by_its_address_its_description_and_its_operations() -> None:
    assert presented(OPEN) == (
        "the web service https://api.example.org/v1, described by /weather.json, "
        "to call only GET /forecast/{city}, POST /alerts"
    )


def test_a_service_with_a_secret_is_presented_with_the_variable_that_holds_it() -> None:
    assert presented(SERVICE) == f"{presented(OPEN)}, with the secret of WEATHER_KEY"
