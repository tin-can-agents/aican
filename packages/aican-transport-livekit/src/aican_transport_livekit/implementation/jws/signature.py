import json
from base64 import urlsafe_b64encode
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

TYPE: Final = "aican-call-key+jwt"


def _encoded(content: bytes) -> bytes:
    return urlsafe_b64encode(content).rstrip(b"=")


def _json(content: Mapping[str, object]) -> bytes:
    return _encoded(json.dumps(dict(content), separators=(",", ":")).encode())


@dataclass(frozen=True, slots=True, kw_only=True)
class Signer:
    signing: Mapping[str, Callable[[bytes], bytes]] = field(repr=False)

    def __call__(self, algorithm: str, statement: Mapping[str, object], /) -> str:
        signed = b".".join((_json({"alg": algorithm, "typ": TYPE}), _json(statement)))
        return b".".join((signed, _encoded(self.signing[algorithm](signed)))).decode()
