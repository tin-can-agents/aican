import logging
import secrets
from base64 import urlsafe_b64encode
from typing import TYPE_CHECKING, Final

from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ec import SECP384R1, EllipticCurvePublicKey
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM1024PublicKey

from aican_transport_livekit.domain.envelope import LeftOut, sealing
from aican_transport_livekit.domain.suite import AES_256_GCM, HKDF_SHA384, MLKEM1024_P384

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from aican_transport_livekit.domain.envelope import Phone, Sealing
    from aican_transport_livekit.domain.suite import Suites

logger = logging.getLogger(__name__)

KEY_BYTES: Final = 32
MLKEM1024_KEY_BYTES: Final = 1568
KDFS: Final = {0x0001: hpke.KDF.HKDF_SHA256, HKDF_SHA384: hpke.KDF.HKDF_SHA384, 0x0003: hpke.KDF.HKDF_SHA512}
AEADS: Final = {
    0x0001: hpke.AEAD.AES_128_GCM,
    AES_256_GCM: hpke.AEAD.AES_256_GCM,
    0x0003: hpke.AEAD.CHACHA20_POLY1305,
}


def new_call_key() -> bytes:
    return secrets.token_urlsafe(KEY_BYTES).encode()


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
    return urlsafe_b64encode(suite.encrypt(key, recipient(each.public_key), info=each.info)).decode()


def _attribute(key: bytes, suites: Suites, phone: Phone, room: str) -> tuple[tuple[str, str], ...]:
    each = sealing(suites, phone, room)
    if isinstance(each, LeftOut):
        logger.warning("the phone %r shares no encryption suite with the bridge: pair it again", phone.name)
        return ()
    try:
        return ((each.attribute, _sealed(key, each)),)
    except ValueError:
        logger.warning("the public key of the phone %r cannot be read: pair it again", phone.name)
        return ()


def wrapped(key: bytes, suites: Suites, phones: Iterable[Phone], room: str) -> Mapping[str, str]:
    return dict(pair for phone in phones for pair in _attribute(key, suites, phone, room))
