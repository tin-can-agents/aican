from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from aican_transport_livekit.domain.envelope import Phone


@dataclass(frozen=True, slots=True, kw_only=True)
class Revoked:
    kept: tuple[Phone, ...]
    gone: tuple[Phone, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class NotPaired:
    ids: tuple[str, ...]


def revoked(phones: tuple[Phone, ...], ids: tuple[str, ...]) -> Revoked | NotPaired:
    unknown = tuple(each for each in ids if each not in {phone.id for phone in phones})
    if unknown:
        return NotPaired(ids=unknown)
    return Revoked(
        kept=tuple(phone for phone in phones if phone.id not in ids),
        gone=tuple(phone for phone in phones if phone.id in ids),
    )
