from dataclasses import replace

from aican_transport_livekit.domain.envelope import (
    Join,
    LeftOut,
    Phone,
    Sealing,
    attribute,
    info,
    sealing,
    statement,
)
from aican_transport_livekit.domain.suite import Suite

HYBRID = Suite(kem=0x0051, kdf=0x0002, aead=0x0002, signature="ML-DSA-87")
NEXT = Suite(kem=0x0051, kdf=0x0003, aead=0x0003, signature="ML-DSA-87")
PHONE = Phone(id="3f2a", name="Marc's phone", public_key=b"public", suites=frozenset({1}))
JOIN = Join(call="c0ffee", room="home", at=1000)
SEALING = Sealing(version=1, suite=HYBRID, phone=PHONE, join=JOIN)


def test_an_envelope_is_sealed_with_the_suite_the_phone_knows() -> None:
    assert sealing({1: HYBRID, 2: NEXT}, PHONE, JOIN) == SEALING


def test_a_new_suite_changes_the_envelope_of_a_phone_that_knows_it() -> None:
    phone = replace(PHONE, suites=frozenset({1, 2}))
    assert sealing({1: HYBRID, 2: NEXT}, phone, JOIN) == Sealing(version=2, suite=NEXT, phone=phone, join=JOIN)


def test_a_phone_that_knows_none_of_the_suites_is_left_out() -> None:
    assert sealing({2: NEXT}, PHONE, JOIN) == LeftOut(phone=PHONE)


def test_the_attribute_of_an_envelope_names_its_suite_and_its_phone() -> None:
    assert attribute(SEALING) == "aican.call_key.1.3f2a"


def test_an_envelope_is_bound_to_its_suite_its_phone_its_call_and_its_room() -> None:
    assert info(SEALING) == b"aican.call_key 1\n3f2a\nc0ffee\nhome"


def test_the_bridge_states_what_it_sealed_for_whom_and_for_which_call() -> None:
    assert statement(SEALING, "sealed") == {
        "aud": "3f2a",
        "room": "home",
        "suite": 1,
        "jti": "c0ffee",
        "iat": 1000,
        "key": "sealed",
    }
