import re
from typing import TYPE_CHECKING, Annotated, ClassVar, Final
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PositiveFloat

from aican_tool_description_openapi.domain.service import Operation, Secret, Service

if TYPE_CHECKING:
    from collections.abc import Mapping

LOOPBACK: Final = frozenset({"localhost", "127.0.0.1", "::1"})
OPERATION: Final = re.compile(r"(GET|HEAD|POST|PUT|PATCH|DELETE|OPTIONS) (/\S*)")


def _an_address_alone(address: str) -> str:
    parts = urlsplit(address)
    secure = parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOOPBACK)
    if not secure or not parts.hostname or parts.username is not None or parts.query or parts.fragment:
        message = "an https address, or an http one of this machine, with no user, query nor fragment"
        raise ValueError(message)
    return address.rstrip("/")


type Address = Annotated[str, AfterValidator(_an_address_alone)]
type Link = Annotated[str, Field(pattern=r"^(https://\S+|/.+|~.*)$")]
type OperationName = Annotated[str, Field(pattern=f"^{OPERATION.pattern}$")]


class OpenapiSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, frozen=True, extra="forbid")

    timeout: PositiveFloat = Field(default=10.0, description="Seconds a linked description has to be read.")


class OpenapiSecret(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    scheme: str = Field(
        min_length=1,
        description=(
            "The security scheme of the description that takes the secret, as it is named under "
            "`components.securitySchemes`: an API key in a header, or an HTTP bearer token."
        ),
    )
    variable: str = Field(
        pattern=r"^[A-Za-z_]\w*$",
        description=(
            "The environment variable of the bridge that holds the secret, never the secret itself, such as "
            "`WEATHER_KEY`. The bridge reads it at each call, and passes it neither to the agent nor to its log."
        ),
    )


class OpenapiService(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    description: Link = Field(
        description="The OpenAPI 3 description of the service, in JSON: an https link or a local path."
    )
    address: Address = Field(
        description=(
            "The address the service is called at, which must be one its description gives, such as "
            "`https://api.example.org/v1`. Nothing else is called, and no redirection is followed."
        )
    )
    operations: tuple[OperationName, ...] = Field(
        min_length=1,
        description=(
            "The operations offered, each its method and its path as in the description, such as "
            "`GET /forecast/{city}`; the service's others are neither offered to the agent nor called."
        ),
    )
    secret: OpenapiSecret | None = Field(
        default=None, description="Where the service's secret is, when it asks for one."
    )


class OpenapiKeys(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")

    openapi: OpenapiService = Field(description="A web service the tool is, by its OpenAPI description.")


def operation_of(text: str) -> Operation:
    method, _, path = text.partition(" ")
    return Operation(method=method, path=path)


def service_of(declared: Mapping[str, object]) -> Service | None:
    if "openapi" not in declared:
        return None
    keys = OpenapiKeys.model_validate({"openapi": declared["openapi"]}).openapi
    return Service(
        description=keys.description,
        address=keys.address,
        operations=tuple(map(operation_of, keys.operations)),
        secret=None if keys.secret is None else Secret(scheme=keys.secret.scheme, variable=keys.secret.variable),
    )
