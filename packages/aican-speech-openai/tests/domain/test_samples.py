from aican_speech_openai.domain.samples import rate_of, whole_samples


def test_a_piece_cut_inside_a_sample_keeps_the_half_sample_for_later() -> None:
    assert whole_samples(b"\x01\x02\x03") == (b"\x01\x02", b"\x03")


def test_whole_samples_leave_nothing_for_later() -> None:
    assert whole_samples(b"\x01\x02") == (b"\x01\x02", b"")


def test_a_server_naming_no_rate_streams_at_24_khz() -> None:
    assert rate_of([]) == 24000


def test_the_first_rate_a_server_names_is_taken() -> None:
    assert rate_of(["48000", "16000"]) == 48000
