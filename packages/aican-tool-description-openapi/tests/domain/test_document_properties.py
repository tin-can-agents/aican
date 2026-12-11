from typing import Final, cast

from aican_tool_description_openapi.domain.document import Offered, offered
from aican_tool_description_openapi.domain.service import Operation, Service
from hypothesis import given
from hypothesis import strategies as st

ADDRESS: Final = "https://api.example.org"
METHODS: Final = ("get", "post", "delete")
PATHS: Final = ("/a", "/b", "/c")
EVERY: Final = tuple(Operation(method=method.upper(), path=path) for path in PATHS for method in METHODS)
DOCUMENT: Final = {
    "openapi": "3.0.3",
    "servers": [{"url": ADDRESS}],
    "paths": {path: {method: {"operationId": "same"} for method in METHODS} for path in PATHS},
}
DECLARED = st.lists(st.sampled_from(EVERY), unique=True, min_size=1).map(tuple[Operation, ...])


def whole(_base: str, url: str) -> str:
    return url


def offered_among(declared: tuple[Operation, ...]) -> set[tuple[str, str]]:
    service = Service(description="/a.json", address=ADDRESS, operations=declared, secret=None)
    offer = offered(DOCUMENT, service, whole)
    paths = cast("dict[str, dict[str, object]]", offer.document["paths"]) if isinstance(offer, Offered) else {}
    return {(method.upper(), path) for path, item in paths.items() for method in item}


@given(DECLARED)
def test_the_operations_offered_are_exactly_those_declared(declared: tuple[Operation, ...]) -> None:
    assert offered_among(declared) == {(each.method, each.path) for each in declared}
