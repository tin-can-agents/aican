from aican_effect_ffmpeg.domain.chain import Compression, Speed, filters_of, linear, rendered

FASTER = Speed(factor=1.2)
NARROWER = Compression(threshold=-20.0, ratio=3.0, attack=10.0, release=150.0, makeup=4.0)
COMPRESSOR = ("acompressor", "threshold=0.1:ratio=3.0:attack=10.0:release=150.0:makeup=1.5848931924611136")


def test_no_decibel_is_a_factor_of_one() -> None:
    assert linear(0.0) == 1.0


def test_twenty_decibels_are_a_factor_of_ten() -> None:
    assert (linear(20.0), linear(-20.0)) == (10.0, 0.1)


def test_the_natural_speed_adds_no_filter() -> None:
    assert Speed(factor=1.0).filters == ()


def test_another_speed_is_set_by_atempo() -> None:
    assert FASTER.filters == (("atempo", "1.2"),)


def test_a_compression_gives_ffmpeg_its_levels_as_factors() -> None:
    assert NARROWER.filters == (COMPRESSOR,)


def test_no_effect_adds_no_filter() -> None:
    assert filters_of(()) == ()


def test_the_effects_of_a_chain_keep_their_order() -> None:
    assert filters_of((NARROWER, FASTER)) == (COMPRESSOR, ("atempo", "1.2"))


def test_a_chain_is_rendered_as_ffmpeg_takes_it() -> None:
    assert rendered((("atempo", "1.2"), ("acompressor", "ratio=3.0"))) == "atempo=1.2,acompressor=ratio=3.0"
