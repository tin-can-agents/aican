import json
from base64 import urlsafe_b64decode
from typing import Final

import pytest
from aican_transport_livekit.implementation.jws.signature import Signer
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA87PrivateKey

KEY: Final = MLDSA87PrivateKey.generate()
SIGN: Final = Signer(signing={"ML-DSA-87": KEY.sign})
STATEMENT: Final = {"aud": "3f2a", "key": "sealed"}


def parts(algorithm: str = "ML-DSA-87") -> list[bytes]:
    return [urlsafe_b64decode(f"{part}==") for part in SIGN(algorithm, STATEMENT).split(".")]


def signed(text: str) -> bytes:
    return text.rpartition(".")[0].encode()


def test_a_signature_names_its_algorithm_and_what_it_signs() -> None:
    assert json.loads(parts()[0]) == {"alg": "ML-DSA-87", "typ": "aican-call-key+jwt"}


def test_a_signature_carries_the_statement() -> None:
    assert json.loads(parts()[1]) == STATEMENT


def test_the_key_of_the_bridge_made_the_signature() -> None:
    text = SIGN("ML-DSA-87", STATEMENT)
    signature = urlsafe_b64decode(text.rpartition(".")[2] + "==")
    KEY.public_key().verify(signature, signed(text))


def test_a_statement_changed_is_no_longer_signed() -> None:
    signature = urlsafe_b64decode(SIGN("ML-DSA-87", STATEMENT).rpartition(".")[2] + "==")
    with pytest.raises(InvalidSignature):
        KEY.public_key().verify(signature, signed(SIGN("ML-DSA-87", {**STATEMENT, "aud": "77"})))


def test_no_padding_is_written() -> None:
    assert "=" not in SIGN("ML-DSA-87", STATEMENT)


def test_an_algorithm_without_a_key_signs_nothing() -> None:
    with pytest.raises(KeyError):
        _ = SIGN("none", STATEMENT)
