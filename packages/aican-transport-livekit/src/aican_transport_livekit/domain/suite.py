from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True, kw_only=True)
class Suite:
    kem: int
    kdf: int
    aead: int


type Suites = Mapping[int, Suite]

MLKEM768_X25519: Final = 0x647A
HKDF_SHA256: Final = 0x0001
AES_256_GCM: Final = 0x0002
SUITES: Final[Suites] = {1: Suite(kem=MLKEM768_X25519, kdf=HKDF_SHA256, aead=AES_256_GCM)}


@dataclass(frozen=True, slots=True, kw_only=True)
class NoCommonSuite:
    offered: frozenset[int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Chosen:
    version: int
    suite: Suite


def chosen(suites: Suites, offered: frozenset[int]) -> Chosen | NoCommonSuite:
    common = suites.keys() & offered
    if not common:
        return NoCommonSuite(offered=offered)
    version = max(common)
    return Chosen(version=version, suite=suites[version])
