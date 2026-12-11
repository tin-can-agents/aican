import logging
from pathlib import Path

import pytest
from aican_transport_livekit.implementation.disk.files import write_private
from aican_transport_livekit.implementation.disk.signing_key import SigningKeyError, signing_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "livekit" / "bridge-key.pem"


def another_kind_of_key() -> bytes:
    return Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


def test_the_key_made_the_first_time_is_the_one_read_after(path: Path) -> None:
    made = signing_key(path)
    assert signing_key(path).private_bytes_raw() == made.private_bytes_raw()


def test_the_key_is_readable_by_its_owner_only(path: Path) -> None:
    _ = signing_key(path)
    assert path.stat().st_mode & 0o777 == 0o600


def test_a_key_made_is_told(path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        _ = signing_key(path)
    assert caplog.messages == [
        f"made the bridge's signing key, {path}: a phone paired before does not know it, pair it again"
    ]


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o620])
def test_a_key_open_to_others_is_refused(path: Path, mode: int) -> None:
    _ = signing_key(path)
    path.chmod(mode)
    with pytest.raises(SigningKeyError, match="chmod 600"):
        _ = signing_key(path)


@pytest.mark.parametrize("content", [b"", b"not a key", another_kind_of_key()])
def test_what_is_not_the_bridges_key_is_refused_and_left_as_it_is(path: Path, content: bytes) -> None:
    write_private(path, content)
    with pytest.raises(SigningKeyError, match="bridge's signing key"):
        _ = signing_key(path)
    assert path.read_bytes() == content
