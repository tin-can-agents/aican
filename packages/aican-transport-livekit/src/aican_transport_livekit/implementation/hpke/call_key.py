import logging
import secrets
from base64 import urlsafe_b64encode
from typing import TYPE_CHECKING, Final

from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey

from aican_transport_livekit.domain.envelope import LeftOut, sealing
from aican_transport_livekit.domain.suite import AES_256_GCM, HKDF_SHA256, MLKEM768_X25519

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from aican_transport_livekit.domain.envelope import Phone, Sealing
    from aican_transport_livekit.domain.suite import Suites

logger = logging.getLogger(__name__)

KEY_BYTES: Final = 32
MLKEM768_KEY_BYTES: Final = 1184
KDFS: Final = {HKDF_SHA256: hpke.KDF.HKDF_SHA256, 0x0002: hpke.KDF.HKDF_SHA384, 0x0003: hpke.KDF.HKDF_SHA512}
AEADS: Final = {
    0x0001: hpke.AEAD.AES_128_GCM,
    AES_256_GCM: hpke.AEAD.AES_256_GCM,
    0x0003: hpke.AEAD.CHACHA20_POLY1305,
}


def new_call_key() -> bytes:
    return secrets.token_urlsafe(KEY_BYTES).encode()


def _x_wing(encoded: bytes) -> hpke.MLKEM768X25519PublicKey:
    return hpke.MLKEM768X25519PublicKey(
        MLKEM768PublicKey.from_public_bytes(encoded[:MLKEM768_KEY_BYTES]),
        X25519PublicKey.from_public_bytes(encoded[MLKEM768_KEY_BYTES:]),
    )


type Recipient = hpke.MLKEM768X25519PublicKey

KEMS: Final[Mapping[int, tuple[hpke.KEM, Callable[[bytes], Recipient]]]] = {
    MLKEM768_X25519: (hpke.KEM.MLKEM768_X25519, _x_wing)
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
