from aican_transport.capabilities import Capabilities


def test_a_transport_that_declares_nothing_is_trusted_with_nothing() -> None:
    assert Capabilities() == Capabilities(
        cancels_echo=False, exact_timing=False, several_speakers=False, overlaps=False
    )
