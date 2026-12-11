import logging
import secrets
from base64 import urlsafe_b64encode
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ec import SECP384R1, EllipticCurvePublicKey
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM1024PublicKey

from aican_transport_livekit.domain.envelope import LeftOut, attribute, info, sealing, statement
from aican_transport_livekit.domain.suite import AES_256_GCM, HKDF_SHA384, MLKEM1024_P384

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from aican_transport_livekit.domain.envelope import Join, Phone, Sealing
    from aican_transport_livekit.domain.suite import Suites

type Sign = Callable[[str, Mapping[str, object]], str]

logger = logging.getLogger(__name__)

KEY_BYTES: Final = 32
CALL_BYTES: Final = 16
MLKEM1024_KEY_BYTES: Final = 1568
KDFS: Final = {0x0001: hpke.KDF.HKDF_SHA256, HKDF_SHA384: hpke.KDF.HKDF_SHA384, 0x0003: hpke.KDF.HKDF_SHA512}
AEADS: Final = {
    0x0001: hpke.AEAD.AES_128_GCM,
    AES_256_GCM: hpke.AEAD.AES_256_GCM,
    0x0003: hpke.AEAD.CHACHA20_POLY1305,
}


def new_call_key() -> bytes:
    return secrets.token_urlsafe(KEY_BYTES).encode()


def new_call() -> str:
    return secrets.token_hex(CALL_BYTES)


type Recipient = hpke.MLKEM1024P384PublicKey


def _mlkem1024_p384(encoded: bytes) -> Recipient:
    return hpke.MLKEM1024P384PublicKey(
        MLKEM1024PublicKey.from_public_bytes(encoded[:MLKEM1024_KEY_BYTES]),
        EllipticCurvePublicKey.from_encoded_point(SECP384R1(), encoded[MLKEM1024_KEY_BYTES:]),
    )


KEMS: Final[Mapping[int, tuple[hpke.KEM, Callable[[bytes], Recipient]]]] = {
    MLKEM1024_P384: (hpke.KEM.MLKEM1024_P384, _mlkem1024_p384)
}


def _sealed(key: bytes, each: Sealing) -> str:
    kem, recipient = KEMS[each.suite.kem]
    suite = hpke.Suite(kem, KDFS[each.suite.kdf], AEADS[each.suite.aead])
    sealed = suite.encrypt(key, recipient(each.phone.public_key), info=info(each))
    return urlsafe_b64encode(sealed).rstrip(b"=").decode()


def _envelope(key: bytes, sign: Sign, suites: Suites, phone: Phone, join: Join) -> tuple[tuple[str, str], ...]:
    each = sealing(suites, phone, join)
    if isinstance(each, LeftOut):
        logger.warning("the phone %r shares no encryption suite with the bridge: pair it again", phone.name)
        return ()
    try:
        sealed = _sealed(key, each)
    except ValueError:
        logger.warning("the public key of the phone %r cannot be read: pair it again", phone.name)
        return ()
    return ((attribute(each), sign(each.suite.signature, statement(each, sealed))),)


@dataclass(frozen=True, slots=True, kw_only=True)
class Envelopes:
    sign: Sign
    suites: Suites

    def __call__(self, key: bytes, phones: Iterable[Phone], join: Join) -> Mapping[str, str]:
        return dict(pair for phone in phones for pair in _envelope(key, self.sign, self.suites, phone, join))
