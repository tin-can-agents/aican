from dataclasses import replace

from aican_transport_livekit.domain.envelope import LeftOut, Phone, Sealing, sealing
from aican_transport_livekit.domain.suite import Suite

HYBRID = Suite(kem=0x0051, kdf=0x0002, aead=0x0002)
NEXT = Suite(kem=0x0051, kdf=0x0003, aead=0x0003)
PHONE = Phone(id="3f2a", name="Marc's phone", public_key=b"public", suites=frozenset({1}))


def test_an_envelope_is_bound_to_its_suite_its_phone_and_its_room() -> None:
    assert sealing({1: HYBRID}, PHONE, "home") == Sealing(
        suite=HYBRID,
        public_key=b"public",
        info=b"aican.call_key 1\n3f2a\nhome",
        attribute="aican.call_key.1.3f2a",
    )


def test_a_new_suite_changes_the_envelope_of_a_phone_that_knows_it() -> None:
    assert sealing({1: HYBRID, 2: NEXT}, replace(PHONE, suites=frozenset({1, 2})), "home") == Sealing(
        suite=NEXT,
        public_key=b"public",
        info=b"aican.call_key 2\n3f2a\nhome",
        attribute="aican.call_key.2.3f2a",
    )


def test_a_new_suite_leaves_the_envelope_of_a_phone_that_does_not_know_it() -> None:
    assert sealing({1: HYBRID, 2: NEXT}, PHONE, "home") == sealing({1: HYBRID}, PHONE, "home")


def test_a_phone_that_knows_none_of_the_suites_is_left_out() -> None:
    assert sealing({2: NEXT}, PHONE, "home") == LeftOut(phone=PHONE)
