import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, TypeIs

from aican_tool_description_openapi.domain.service import Operation, Service, said

if TYPE_CHECKING:
    from aican_tool_description_openapi.domain.service import Secret

NOT_NAME: Final = re.compile(r"[^a-z0-9]+")
LONGEST_NAME: Final = 56
METHODS: Final = frozenset({"get", "head", "post", "put", "patch", "delete", "options", "trace"})
SECURE: Final = "https://"
AT_ITS_ROOT: Final = ({"url": "/"},)

type Document = Mapping[str, object]
type Joined = Callable[[str, str], str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Header:
    name: str
    prefix: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Offered:
    document: Document
    address: str
    header: Header | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    reason: str


def _is_table(value: object) -> TypeIs[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeIs[list[object]]:
    return isinstance(value, list)


def _table(value: object) -> Document:
    return value if _is_table(value) else {}


def name_of(operation: Operation) -> str:
    return NOT_NAME.sub("_", said(operation).lower()).strip("_")


def _addresses(document: Document, description: str, joined: Joined) -> frozenset[str]:
    servers = document.get("servers")
    listed = servers if _is_list(servers) and servers else AT_ITS_ROOT
    base = description if description.startswith(SECURE) else ""
    urls = (url for each in listed if isinstance(url := _table(each).get("url"), str) and "{" not in url)
    return frozenset(joined(base, url).rstrip("/") for url in urls)


def _methods(item: Document) -> dict[str, object]:
    return {name: value for name, value in item.items() if name in METHODS}


def _every_operation(document: Document) -> str:
    return ", ".join(
        f"{method.upper()} {path}"
        for path, item in _table(document.get("paths")).items()
        for method in _methods(_table(item))
    )


def _operation(document: Document, operation: Operation) -> Document | Refused:
    item = _table(_table(document.get("paths")).get(operation.path))
    found = item.get(operation.method.lower())
    if not _is_table(found):
        listed = _every_operation(document)
        return Refused(reason=f"its description has no operation {said(operation)}; it has {listed or 'none'}")
    if "servers" in item or "servers" in found:
        return Refused(reason=f"{said(operation)} is called at an address of its own")
    return found


def _header(document: Document, secret: Secret) -> Header | Refused:
    schemes = _table(_table(document.get("components")).get("securitySchemes"))
    scheme = _table(schemes.get(secret.scheme))
    name = scheme.get("name")
    match scheme.get("type"), scheme.get("in"), scheme.get("scheme"):
        case "apiKey", "header", _ if isinstance(name, str):
            return Header(name=name, prefix="")
        case "http", _, str(kind) if kind.lower() == "bearer":
            return Header(name="Authorization", prefix="Bearer ")
        case _:
            listed = ", ".join(schemes) or "none"
            told = "is no API key in a header nor bearer token of its description"
            return Refused(reason=f"the security scheme {secret.scheme} {told}, which has {listed}")


def _kept(document: Document, operations: Mapping[Operation, Document]) -> Document:
    paths = _table(document.get("paths"))
    kept: dict[str, object] = {
        path: {
            **{name: value for name, value in _table(paths[path]).items() if name not in METHODS},
            **{
                operation.method.lower(): {
                    **{name: value for name, value in found.items() if name != "callbacks"},
                    "operationId": name_of(operation),
                }
                for operation, found in operations.items()
                if operation.path == path
            },
        }
        for path in dict.fromkeys(operation.path for operation in operations)
    }
    return {**{name: value for name, value in document.items() if name != "webhooks"}, "paths": kept}


def _unnamable(operations: tuple[Operation, ...]) -> Refused | None:
    names = [name_of(each) for each in operations]
    long = next((each for each in operations if len(name_of(each)) > LONGEST_NAME), None)
    if long is not None:
        return Refused(reason=f"{said(long)} is too long to be named")
    if len(set(names)) != len(names):
        return Refused(reason="two operations have the same name")
    return None


def _refusal(document: Document, service: Service, joined: Joined) -> Refused | None:
    version = document.get("openapi")
    if not isinstance(version, str) or not version.startswith("3."):
        return Refused(reason="its description is not OpenAPI 3")
    addresses = _addresses(document, service.description, joined)
    if service.address not in addresses:
        listed = ", ".join(sorted(addresses))
        return Refused(reason=f"its description does not give the address {service.address}, but {listed or 'none'}")
    return _unnamable(service.operations)


def offered(document: object, service: Service, joined: Joined) -> Offered | Refused:
    whole = _table(document)
    refusal = _refusal(whole, service, joined)
    if refusal is not None:
        return refusal
    found = {each: _operation(whole, each) for each in service.operations}
    unfound = next((each for each in found.values() if isinstance(each, Refused)), None)
    if unfound is not None:
        return unfound
    header = None if service.secret is None else _header(whole, service.secret)
    if isinstance(header, Refused):
        return header
    kept = _kept(whole, {each: value for each, value in found.items() if not isinstance(value, Refused)})
    return Offered(document=kept, address=service.address, header=header)


def headers_of(offered: Offered, secret: str | None) -> dict[str, str]:
    if offered.header is None or secret is None:
        return {}
    return {offered.header.name: f"{offered.header.prefix}{secret}"}
