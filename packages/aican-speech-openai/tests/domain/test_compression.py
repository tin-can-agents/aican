from aican_speech_openai.domain.compression import Compression, compressing, compression, fingerprint, linear

SPEECH = Compression(threshold=-20.0, ratio=3.0, attack=10.0, release=150.0, makeup=4.0)


def test_no_decibel_is_a_factor_of_one() -> None:
    assert linear(0.0) == 1.0


def test_twenty_decibels_are_a_factor_of_ten() -> None:
    assert (linear(20.0), linear(-20.0)) == (10.0, 0.1)


def test_a_compression_is_named_by_its_filter_and_every_value() -> None:
    assert SPEECH.fingerprint == "acompressor -20.0 3.0 10.0 150.0 4.0"


def test_a_compression_gives_ffmpeg_its_levels_as_factors() -> None:
    assert SPEECH.arguments == "threshold=0.1:ratio=3.0:attack=10.0:release=150.0:makeup=1.5848931924611136"


def test_a_compressor_that_is_off_compresses_nothing() -> None:
    assert compression(enabled=False, levels=SPEECH) is None


def test_a_compressor_that_is_on_keeps_every_value() -> None:
    assert compression(enabled=True, levels=SPEECH) is SPEECH


def test_no_compression_adds_no_filter() -> None:
    assert compressing(None) == ()


def test_a_compression_adds_its_filter_then_brings_the_samples_back_to_16_bits() -> None:
    assert compressing(SPEECH) == (("acompressor", SPEECH.arguments), ("aformat", "sample_fmts=s16"))


def test_no_compression_leaves_the_fingerprint_alone() -> None:
    assert fingerprint(None) == ""


def test_a_compression_adds_its_name_to_the_fingerprint() -> None:
    assert fingerprint(SPEECH) == " acompressor -20.0 3.0 10.0 150.0 4.0"
