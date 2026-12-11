from aican_effect_ffmpeg.domain.chain import (
    Compression,
    Loudness,
    Speed,
    filters_of,
    fingerprint_of,
    linear,
    rendered,
    stages_of,
)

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


NORMAL = Loudness(target=-23.0)


def test_a_sound_gets_the_gain_that_brings_it_to_the_loudness_asked() -> None:
    assert NORMAL.gain(-26.5) == ("volume", "3.5dB")


def test_a_sound_with_no_loudness_gets_no_gain() -> None:
    assert NORMAL.gain(None) == ("volume", "0.0dB")


def test_no_effect_makes_no_stage() -> None:
    assert stages_of(()) == ()


def test_an_effect_that_changes_nothing_makes_no_stage() -> None:
    assert stages_of((Speed(factor=1.0),)) == ()


def test_the_filters_that_follow_each_other_are_one_stage() -> None:
    assert stages_of((NARROWER, FASTER)) == ((COMPRESSOR, ("atempo", "1.2")),)


def test_a_loudness_is_a_stage_of_its_own() -> None:
    assert stages_of((FASTER, NORMAL, NARROWER)) == ((("atempo", "1.2"),), NORMAL, (COMPRESSOR,))


def test_a_loudness_that_comes_first_is_the_first_stage() -> None:
    assert stages_of((NORMAL, FASTER)) == (NORMAL, (("atempo", "1.2"),))


def test_the_fingerprint_names_every_stage_in_its_order() -> None:
    assert fingerprint_of((NORMAL, FASTER, NORMAL)) == "ebur128=target=-23.0,atempo=1.2,ebur128=target=-23.0"
