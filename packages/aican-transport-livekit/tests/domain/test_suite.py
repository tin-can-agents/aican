from aican_transport_livekit.domain.suite import SUITES, Chosen, NoCommonSuite, Suite, chosen

X_WING = Suite(kem=0x647A, kdf=0x0001, aead=0x0002)
NEXT = Suite(kem=0x647A, kdf=0x0003, aead=0x0003)


def test_the_first_suite_is_x_wing_with_hkdf_sha256_and_aes_256_gcm() -> None:
    assert SUITES[1] == X_WING


def test_the_suite_both_sides_know_is_chosen() -> None:
    assert chosen({1: X_WING, 2: NEXT}, frozenset({1})) == Chosen(version=1, suite=X_WING)


def test_the_latest_suite_both_sides_know_is_chosen() -> None:
    assert chosen({1: X_WING, 2: NEXT}, frozenset({1, 2, 3})) == Chosen(version=2, suite=NEXT)


def test_no_suite_is_chosen_that_one_side_does_not_know() -> None:
    assert chosen({1: X_WING}, frozenset({2})) == NoCommonSuite(offered=frozenset({2}))
