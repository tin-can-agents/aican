from dataclasses import dataclass
from enum import Enum


class Transport(Enum):
    ACP = "acp"
    HTTP = "http"


@dataclass(frozen=True, slots=True, kw_only=True)
class Unreachable:
    pass


def transport(*, over_acp: bool, over_http: bool) -> Transport | Unreachable:
    if over_acp:
        return Transport.ACP
    if over_http:
        return Transport.HTTP
    return Unreachable()
