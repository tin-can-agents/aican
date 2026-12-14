from dataclasses import replace
from typing import Final

import pytest
from aican_tool_description_openapi.domain.document import Header, Offered, Refused, headers_of, name_of, offered
from aican_tool_description_openapi.domain.service import Operation, Secret, Service

ADDRESS: Final = "https://api.example.org/v1"
FORECAST: Final = Operation(method="GET", path="/forecast/{city}")
ALERT: Final = Operation(method="POST", path="/alerts")
SERVICE: Final = Service(description="/weather.json", address=ADDRESS, operations=(FORECAST,), secret=None)
READING: Final[dict[str, object]] = {"operationId": "read", "summary": "Forecast", "callbacks": {"done": {}}}
PARAMETERS: Final = [{"name": "city", "in": "path"}]
DOCUMENT: Final[dict[str, object]] = {
    "openapi": "3.1.0",
    "servers": [{"url": f"{ADDRESS}/"}],
    "paths": {
        "/forecast/{city}": {"parameters": PARAMETERS, "get": READING, "delete": {"operationId": "erase"}},
        "/alerts": {"post": {}},
        "/users": {"get": {}},
    },
    "components": {
        "securitySchemes": {
            "Key": {"type": "apiKey", "in": "header", "name": "X-Key"},
            "Token": {"type": "http", "scheme": "Bearer"},
            "Query": {"type": "apiKey", "in": "query", "name": "key"},
            "Unnamed": {"type": "apiKey", "in": "header"},
            "Basic": {"type": "http", "scheme": "basic"},
            "Schemeless": {"type": "http"},
            "OAuth": {"type": "oauth2"},
        }
    },
    "webhooks": {"new": {}},
}


def joined(base: str, url: str) -> str:
    return url if url.startswith("https://") else f"{base}>{url}"


def keyed(scheme: str) -> Service:
    return replace(SERVICE, secret=Secret(scheme=scheme, variable="WEATHER_KEY"))


def offer_of(service: Service) -> Offered:
    offer = offered(DOCUMENT, service, joined)
    assert isinstance(offer, Offered)
    return offer


def reason_of(document: object, service: Service) -> str:
    offer = offered(document, service, joined)
    return offer.reason if isinstance(offer, Refused) else ""


def test_only_the_operations_declared_are_offered() -> None:
    assert offer_of(SERVICE).document["paths"] == {
        "/forecast/{city}": {
            "parameters": PARAMETERS,
            "get": {"operationId": "get_forecast_city", "summary": "Forecast"},
        }
    }


def test_every_operation_declared_is_offered() -> None:
    erase = Operation(method="DELETE", path="/forecast/{city}")
    assert offer_of(replace(SERVICE, operations=(FORECAST, erase, ALERT))).document["paths"] == {
        "/forecast/{city}": {
            "parameters": PARAMETERS,
            "get": {"operationId": "get_forecast_city", "summary": "Forecast"},
            "delete": {"operationId": "delete_forecast_city"},
        },
        "/alerts": {"post": {"operationId": "post_alerts"}},
    }


def test_the_rest_of_the_description_is_kept_but_what_the_service_calls_by_itself() -> None:
    kept = {name: value for name, value in offer_of(SERVICE).document.items() if name != "paths"}
    assert kept == {name: value for name, value in DOCUMENT.items() if name not in {"paths", "webhooks"}}


def test_the_name_of_an_operation_comes_from_its_method_and_its_path_alone() -> None:
    assert name_of(FORECAST) == "get_forecast_city"


def test_a_service_is_called_at_its_address_without_a_secret() -> None:
    offer = offer_of(SERVICE)
    assert (offer.address, offer.header) == (ADDRESS, None)


@pytest.mark.parametrize(
    ("scheme", "header"),
    [("Key", Header(name="X-Key", prefix="")), ("Token", Header(name="Authorization", prefix="Bearer "))],
)
def test_the_secret_goes_where_the_security_scheme_says(scheme: str, header: Header) -> None:
    assert offer_of(keyed(scheme)).header == header


ELSEWHERE: Final = "is no API key in a header nor bearer token of its description, which has"


@pytest.mark.parametrize("scheme", ["Query", "Unnamed", "Basic", "Schemeless", "OAuth", "Missing"])
def test_any_other_security_scheme_is_refused(scheme: str) -> None:
    assert reason_of(DOCUMENT, keyed(scheme)) == (
        f"the security scheme {scheme} {ELSEWHERE} Key, Token, Query, Unnamed, Basic, Schemeless, OAuth"
    )


def test_a_description_without_a_security_scheme_says_it_has_none() -> None:
    document = {name: value for name, value in DOCUMENT.items() if name != "components"}
    assert reason_of(document, keyed("Key")) == f"the security scheme Key {ELSEWHERE} none"


@pytest.mark.parametrize("version", ["2.0", None, 3.1])
def test_a_description_of_another_version_is_refused(version: object) -> None:
    assert reason_of({**DOCUMENT, "openapi": version}, SERVICE) == "its description is not OpenAPI 3"


@pytest.mark.parametrize("document", [None, [], "openapi: 3.1.0", {}])
def test_a_document_of_another_kind_is_refused(document: object) -> None:
    assert reason_of(document, SERVICE) == "its description is not OpenAPI 3"


def test_an_address_the_description_does_not_give_is_refused() -> None:
    service = replace(SERVICE, address="https://elsewhere.example.org")
    assert reason_of(DOCUMENT, service) == (
        f"its description does not give the address https://elsewhere.example.org, but {ADDRESS}"
    )


def test_every_address_the_description_gives_is_listed_in_order_with_the_refusal() -> None:
    servers = [{"url": "https://b.example.org"}, {"url": "https://a.example.org"}]
    assert reason_of({**DOCUMENT, "servers": servers}, SERVICE) == (
        f"its description does not give the address {ADDRESS}, but https://a.example.org, https://b.example.org"
    )


def test_an_address_is_kept_whole_but_its_final_slash() -> None:
    service = replace(SERVICE, address="https://api.example.org/X")
    assert not reason_of({**DOCUMENT, "servers": [{"url": "https://api.example.org/X/"}]}, service)


@pytest.mark.parametrize("servers", [[{"url": "https://{region}.example.org"}], [{}], ["https"]])
def test_an_address_to_complete_is_not_given(servers: list[object]) -> None:
    reason = f"its description does not give the address {ADDRESS}, but none"
    assert reason_of({**DOCUMENT, "servers": servers}, SERVICE) == reason


LINK: Final = "https://api.example.org/weather.json"


def test_an_address_relative_to_a_link_is_followed_from_it() -> None:
    service = replace(SERVICE, description=LINK, address=f"{LINK}>/v1")
    assert not reason_of({**DOCUMENT, "servers": [{"url": "/v1/"}]}, service)


def test_an_address_relative_to_a_file_is_followed_from_nowhere() -> None:
    assert reason_of({**DOCUMENT, "servers": [{"url": "/v1"}]}, SERVICE) == (
        f"its description does not give the address {ADDRESS}, but >/v1"
    )


@pytest.mark.parametrize("servers", [[], None])
def test_without_a_server_a_service_is_at_the_root_of_its_link(servers: object) -> None:
    service = replace(SERVICE, description=LINK, address=f"{LINK}>")
    assert not reason_of({**DOCUMENT, "servers": servers}, service)


@pytest.mark.parametrize(
    "operation",
    [
        Operation(method="PUT", path="/alerts"),
        Operation(method="GET", path="/nowhere"),
        Operation(method="PARAMETERS", path="/forecast/{city}"),
    ],
)
def test_an_operation_the_description_lacks_is_refused_with_those_it_has(operation: Operation) -> None:
    service = replace(SERVICE, operations=(FORECAST, operation))
    assert reason_of(DOCUMENT, service) == (
        f"its description has no operation {operation.method} {operation.path}; "
        "it has GET /forecast/{city}, DELETE /forecast/{city}, POST /alerts, GET /users"
    )


def test_a_description_without_an_operation_says_it_has_none() -> None:
    assert reason_of({**DOCUMENT, "paths": {}}, SERVICE) == (
        "its description has no operation GET /forecast/{city}; it has none"
    )


@pytest.mark.parametrize(
    "item", [{"get": {"servers": [{"url": "https://other.example.org"}]}}, {"servers": [], "get": {}}]
)
def test_an_operation_called_elsewhere_is_refused(item: dict[str, object]) -> None:
    assert reason_of({**DOCUMENT, "paths": {"/forecast/{city}": item}}, SERVICE) == (
        "GET /forecast/{city} is called at an address of its own"
    )


def test_two_operations_of_the_same_name_are_refused() -> None:
    twice = (Operation(method="GET", path="/a/b"), Operation(method="GET", path="/a-b"))
    assert reason_of(DOCUMENT, replace(SERVICE, operations=twice)) == "two operations have the same name"


@pytest.mark.parametrize(
    ("length", "reason"), [(51, "its description has no operation"), (52, "is too long to be named")]
)
def test_an_operation_whose_name_would_be_cut_is_refused(length: int, reason: str) -> None:
    service = replace(SERVICE, operations=(Operation(method="POST", path=f"/{'x' * length}"),))
    assert reason in reason_of(DOCUMENT, service)


def test_the_secret_is_sent_in_its_header() -> None:
    offer = Offered(document={}, address=ADDRESS, header=Header(name="Authorization", prefix="Bearer "))
    assert headers_of(offer, "s3") == {"Authorization": "Bearer s3"}


@pytest.mark.parametrize(("header", "secret"), [(None, "s3"), (Header(name="X-Key", prefix=""), None)])
def test_without_a_secret_or_a_place_for_it_nothing_is_sent(header: Header | None, secret: str | None) -> None:
    assert headers_of(Offered(document={}, address=ADDRESS, header=header), secret) == {}
