import logging
from typing import TYPE_CHECKING, Final

from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA87PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_pem_private_key,
)

from aican_transport_livekit.implementation.disk.files import kept, write_private

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

NAME: Final = "bridge-key.pem"
OTHERS: Final = 0o077


class SigningKeyError(Exception):
    pass


def _made(path: Path) -> MLDSA87PrivateKey:
    key = MLDSA87PrivateKey.generate()
    write_private(path, key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    logger.warning("made the bridge's signing key, %s: a phone paired before does not know it, pair it again", path)
    return key


def _read(path: Path) -> MLDSA87PrivateKey:
    if path.stat().st_mode & OTHERS:
        message = f"the bridge's signing key is open to other users: chmod 600 {path}"
        raise SigningKeyError(message)
    try:
        key = load_pem_private_key(path.read_bytes(), password=None)
    except ValueError as error:
        message = f"the bridge's signing key cannot be read: {path}"
        raise SigningKeyError(message) from error
    if not isinstance(key, MLDSA87PrivateKey):
        message = f"the bridge's signing key is not one of ML-DSA-87: {path}"
        raise SigningKeyError(message)
    return key


def signing_key(path: Path | None) -> MLDSA87PrivateKey:
    found = kept(path, NAME)
    return _read(found) if found.exists() else _made(found)
