from aican_transport_livekit.domain.suite import SUITES, Chosen, NoCommonSuite, Suite, chosen

HYBRID = Suite(kem=0x0051, kdf=0x0002, aead=0x0002, signature="ML-DSA-87")
NEXT = Suite(kem=0x0051, kdf=0x0003, aead=0x0003, signature="ML-DSA-87")


def test_the_first_suite_is_mlkem1024_p384_with_hkdf_sha384_aes_256_gcm_and_ml_dsa_87() -> None:
    assert SUITES[1] == HYBRID


def test_the_suite_both_sides_know_is_chosen() -> None:
    assert chosen({1: HYBRID, 2: NEXT}, frozenset({1})) == Chosen(version=1, suite=HYBRID)


def test_the_latest_suite_both_sides_know_is_chosen() -> None:
    assert chosen({1: HYBRID, 2: NEXT}, frozenset({1, 2, 3})) == Chosen(version=2, suite=NEXT)


def test_no_suite_is_chosen_that_one_side_does_not_know() -> None:
    assert chosen({1: HYBRID}, frozenset({2})) == NoCommonSuite(offered=frozenset({2}))
