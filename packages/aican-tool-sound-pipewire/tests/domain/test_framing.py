from aican_tool_sound_pipewire.domain.framing import whole


def test_whole_samples_pass_unchanged() -> None:
    assert whole(b"", b"\x01\x00\x02\x00") == (b"\x01\x00\x02\x00", b"")


def test_the_half_of_a_sample_waits_for_the_next_chunk() -> None:
    assert whole(b"", b"\x01\x00\x02") == (b"\x01\x00", b"\x02")


def test_the_half_kept_completes_the_next_chunk() -> None:
    assert whole(b"\x02", b"\x00\x03\x00") == (b"\x02\x00\x03\x00", b"")


def test_a_single_byte_is_kept() -> None:
    assert whole(b"", b"\x01") == (b"", b"\x01")
