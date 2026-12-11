import os
import sys
from argparse import ArgumentParser, Namespace
from typing import TYPE_CHECKING
from urllib.parse import urljoin

import anyio

from aican_tool_description_openapi.domain.document import Refused, offered
from aican_tool_description_openapi.domain.service import Secret, Service
from aican_tool_description_openapi.implementation.document.link import LinkedDocument, Unread
from aican_tool_description_openapi.implementation.fastmcp.engine import ON_STDIO, server_of
from aican_tool_description_openapi.settings import OpenapiSettings, operation_of

if TYPE_CHECKING:
    from aican_tool_description_openapi.domain.document import Offered
    from aican_tool_description_openapi.implementation.fastmcp.engine import Run


class ServeOptions(Namespace):
    def __init__(self) -> None:
        super().__init__()
        self.description: str = ""
        self.address: str = ""
        self.operation: list[str] = []
        self.scheme: str | None = None
        self.variable: str | None = None


def service_asked(arguments: list[str] | None) -> Service:
    parser = ArgumentParser(description="Serve over MCP the operations of a web service the user declared.")
    _ = parser.add_argument("--description", required=True, help="the OpenAPI description, a link or a path")
    _ = parser.add_argument("--address", required=True, help="the address the service is called at")
    _ = parser.add_argument("--operation", action="append", required=True, help="a method and its path")
    _ = parser.add_argument("--scheme", help="the security scheme that takes the secret")
    _ = parser.add_argument("--variable", help="the environment variable that holds the secret")
    options = parser.parse_args(arguments, namespace=ServeOptions())
    return Service(
        description=options.description,
        address=options.address,
        operations=tuple(map(operation_of, options.operation)),
        secret=None
        if options.scheme is None or options.variable is None
        else Secret(scheme=options.scheme, variable=options.variable),
    )


def secret_of(service: Service) -> str | None:
    if service.secret is None:
        return None
    value = os.environ.get(service.secret.variable)
    if not value:
        sys.exit(f"the variable {service.secret.variable} is not set")
    return value


async def offer_of(service: Service) -> Offered:
    document = await LinkedDocument(timeout=OpenapiSettings().timeout).document(service.description)
    if isinstance(document, Unread):
        sys.exit(document.reason)
    offer = offered(document, service, urljoin)
    if isinstance(offer, Refused):
        sys.exit(offer.reason)
    return offer


async def _serve(service: Service, secret: str | None, run: Run) -> None:
    await run(server_of(await offer_of(service), secret))


def main(arguments: list[str] | None = None, *, run: Run = ON_STDIO) -> None:
    service = service_asked(arguments)
    anyio.run(_serve, service, secret_of(service), run)
