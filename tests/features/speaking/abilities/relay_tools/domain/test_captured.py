from aican.features.speaking.abilities.relay_tools.domain.captured import audible


def test_silence_is_not_audible() -> None:
    assert not audible(b"\x00\x00\x00\x00")


def test_nothing_is_not_audible() -> None:
    assert not audible(b"")


def test_a_single_sound_is_audible() -> None:
    assert audible(b"\x00\x00\x01\x00")
