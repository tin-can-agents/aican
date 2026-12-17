from aican_transport.capabilities import NO_CAPABILITIES, Capabilities


def test_a_transport_that_declares_nothing_is_trusted_with_nothing() -> None:
    assert (
        Capabilities(
            cancels_echo=False,
            exact_timing=False,
            several_speakers=False,
            overlaps=False,
            tells_presence=False,
            carries_text=False,
        )
        == NO_CAPABILITIES
    )
