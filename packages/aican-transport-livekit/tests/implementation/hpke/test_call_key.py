import json
import logging
from base64 import urlsafe_b64decode
from collections.abc import Mapping
from dataclasses import replace
from typing import cast

import pytest
from aican_transport_livekit.domain.envelope import Join, Phone
from aican_transport_livekit.domain.suite import SUITES, Suite, Suites
from aican_transport_livekit.implementation.hpke.call_key import Envelopes, new_call, new_call_key
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ec import SECP384R1, generate_private_key
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM1024PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

ML_KEM = MLKEM1024PrivateKey.generate()
P384 = generate_private_key(SECP384R1())
PRIVATE = hpke.MLKEM1024P384PrivateKey(ML_KEM, P384)
PUBLIC = ML_KEM.public_key().public_bytes_raw() + P384.public_key().public_bytes(
    Encoding.X962, PublicFormat.UncompressedPoint
)
PHONE = Phone(id="3f2a", name="Marc's phone", public_key=PUBLIC, suites=frozenset({1}))
BOTH = frozenset({1, 2})
NEXT = {**SUITES, 2: Suite(kem=0x0051, kdf=0x0003, aead=0x0003, signature="next")}
KEY = b"the key of a call"
JOIN = Join(call="c0ffee", room="home", at=1000)
HYBRID = hpke.Suite(hpke.KEM.MLKEM1024_P384, hpke.KDF.HKDF_SHA384, hpke.AEAD.AES_256_GCM)
HYBRID_NEXT = hpke.Suite(hpke.KEM.MLKEM1024_P384, hpke.KDF.HKDF_SHA512, hpke.AEAD.CHACHA20_POLY1305)


def signed(algorithm: str, statement: Mapping[str, object], /) -> str:
    return f"{algorithm} {json.dumps(dict(statement))}"


def wrapped(key: bytes, suites: Suites, phones: tuple[Phone, ...], join: Join = JOIN) -> dict[str, dict[str, object]]:
    envelopes = Envelopes(sign=signed, suites=suites)(key, phones, join)
    return {name: cast("dict[str, object]", json.loads(each.split(" ", 1)[1])) for name, each in envelopes.items()}


def sealed_in(envelope: dict[str, object]) -> bytes:
    return urlsafe_b64decode(str(envelope["key"]) + "==")


def opened(
    envelope: dict[str, object], *, suite: hpke.Suite = HYBRID, private: hpke.MLKEM1024P384PrivateKey = PRIVATE
) -> bytes:
    return suite.decrypt(sealed_in(envelope), private, info=b"aican.call_key 1\n3f2a\nc0ffee\nhome")


def someone_else() -> hpke.MLKEM1024P384PrivateKey:
    return hpke.MLKEM1024P384PrivateKey(MLKEM1024PrivateKey.generate(), generate_private_key(SECP384R1()))


def test_a_phone_opens_the_envelope_made_for_it() -> None:
    assert opened(wrapped(KEY, SUITES, (PHONE,))["aican.call_key.1.3f2a"]) == KEY


def test_nobody_else_opens_the_envelope_of_a_phone() -> None:
    sealed = wrapped(KEY, SUITES, (PHONE,))["aican.call_key.1.3f2a"]
    with pytest.raises(InvalidTag):
        _ = opened(sealed, private=someone_else())


def test_an_envelope_opens_for_no_other_room() -> None:
    sealed = wrapped(KEY, SUITES, (PHONE,), replace(JOIN, room="elsewhere"))["aican.call_key.1.3f2a"]
    with pytest.raises(InvalidTag):
        _ = opened(sealed)


def test_an_envelope_holds_what_the_hybrid_encapsulates_then_the_key_and_its_tag() -> None:
    sealed = sealed_in(wrapped(KEY, SUITES, (PHONE,))["aican.call_key.1.3f2a"])
    assert len(sealed) == 1665 + len(KEY) + 16


def test_an_envelope_opens_for_no_other_call() -> None:
    sealed = wrapped(KEY, SUITES, (PHONE,), replace(JOIN, call="decade"))["aican.call_key.1.3f2a"]
    with pytest.raises(InvalidTag):
        _ = opened(sealed)


@pytest.mark.parametrize(("suites", "algorithm"), [(SUITES, "ML-DSA-87"), (NEXT, "next")])
def test_an_envelope_is_signed_with_the_algorithm_of_its_suite(suites: Suites, algorithm: str) -> None:
    envelopes = Envelopes(sign=signed, suites=suites)(KEY, (replace(PHONE, suites=BOTH),), JOIN)
    assert [each.split(" ", 1)[0] for each in envelopes.values()] == [algorithm]


def test_each_phone_has_its_envelope() -> None:
    phones = (PHONE, replace(PHONE, id="77"))
    assert list(wrapped(KEY, SUITES, phones)) == ["aican.call_key.1.3f2a", "aican.call_key.1.77"]


def test_the_suite_changes_by_what_the_phone_and_the_bridge_know() -> None:
    sealed = wrapped(KEY, NEXT, (replace(PHONE, suites=BOTH),))["aican.call_key.2.3f2a"]
    assert HYBRID_NEXT.decrypt(sealed_in(sealed), PRIVATE, info=b"aican.call_key 2\n3f2a\nc0ffee\nhome") == KEY


def test_a_phone_that_shares_no_suite_gets_no_envelope_and_the_log_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        envelopes = wrapped(KEY, SUITES, (replace(PHONE, suites=frozenset({9})),))
    assert (envelopes, caplog.messages) == (
        {},
        ['the phone "Marc\'s phone" shares no encryption suite with the bridge: pair it again'],
    )


def test_the_public_key_of_a_phone_holds_its_two_halves() -> None:
    assert len(PUBLIC) == 1665


def test_a_phone_whose_key_cannot_be_read_gets_no_envelope_and_the_log_says_so(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        envelopes = wrapped(KEY, SUITES, (replace(PHONE, public_key=b"short"),))
    assert (envelopes, caplog.messages) == (
        {},
        ['the public key of the phone "Marc\'s phone" cannot be read: pair it again'],
    )


def test_a_call_key_holds_256_bits_drawn_at_random_written_as_text() -> None:
    assert len(urlsafe_b64decode(new_call_key() + b"=")) == 32


def test_two_calls_never_share_a_key() -> None:
    assert new_call_key() != new_call_key()


def test_two_joins_never_share_a_call() -> None:
    assert new_call() != new_call()
