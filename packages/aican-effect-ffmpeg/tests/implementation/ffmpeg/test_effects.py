import math
from itertools import pairwise

import numpy as np
import pytest
from aican_audio.loudness import loudness_of
from aican_audio.pcm import duration
from aican_effect_ffmpeg.domain.chain import Compression, Link, Loudness, Speed
from aican_effect_ffmpeg.implementation.ffmpeg.effects import FfmpegEffects, ffmpeg_effects

RATE = 48000
SPEECH_COMPRESSION = Compression(threshold=-20.0, ratio=3.0, attack=10.0, release=150.0, makeup=4.0)


def tone(frequency: float, seconds: float, amplitude: float = 10000) -> bytes:
    times = np.arange(round(RATE * seconds)) / RATE
    return (np.sin(2 * np.pi * frequency * times) * amplitude).astype(np.int16).tobytes()


def loud_then_soft() -> bytes:
    return tone(440, 1.0, 20000) + tone(440, 1.0, 2000)


def level(pcm: bytes) -> float:
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float64)
    return 20 * math.log10(math.sqrt(float(np.mean(samples**2))))


def gap_between_passages(pcm: bytes) -> float:
    second = RATE * 2
    return level(pcm[second // 2 : second]) - level(pcm[second + second // 2 : second * 2])


def effects(*chain: Link) -> FfmpegEffects:
    return ffmpeg_effects(chain, rate=RATE)


def processed(pcm: bytes, *chain: Link) -> bytes:
    return effects(*chain).whole(pcm)


def stretch(pcm: bytes, factor: float) -> bytes:
    return processed(pcm, Speed(factor=factor))


def dominant_frequency(pcm: bytes) -> float:
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float64)
    spectrum = np.abs(np.fft.rfft(samples))
    return int(np.argmax(spectrum)) * RATE / samples.size


def test_the_natural_pace_keeps_the_audio_as_it_is() -> None:
    assert stretch(tone(440, 1.0), 1.0) == tone(440, 1.0)


def test_no_audio_stays_no_audio() -> None:
    assert stretch(b"", 1.2) == b""


def test_a_faster_pace_shortens_the_audio() -> None:
    assert duration(stretch(tone(440, 1.2), 1.2), RATE) == pytest.approx(1.0, abs=0.05)


def test_a_slower_pace_lengthens_the_audio() -> None:
    assert duration(stretch(tone(440, 1.0), 0.5), RATE) == pytest.approx(2.0, abs=0.05)


def test_a_faster_pace_keeps_the_pitch() -> None:
    assert dominant_frequency(stretch(tone(440, 2.0), 1.5)) == pytest.approx(440, abs=5)


def paced_in_pieces(pcm: bytes, factor: float, piece: float) -> list[bytes]:
    paced = effects(Speed(factor=factor)).started()
    size = round(RATE * piece) * 2
    return [*(paced.push(pcm[start : start + size]) for start in range(0, len(pcm), size)), paced.end()]


def test_the_first_piece_is_paced_before_the_rest_arrives() -> None:
    assert duration(paced_in_pieces(tone(440, 2.0), 1.2, 0.4)[0], RATE) >= 0.25


def test_audio_paced_in_pieces_lasts_as_long_as_audio_paced_whole() -> None:
    pieces = paced_in_pieces(tone(440, 2.0), 1.2, 0.4)
    assert duration(b"".join(pieces), RATE) == pytest.approx(duration(stretch(tone(440, 2.0), 1.2), RATE), abs=0.05)


def test_the_natural_pace_lets_each_piece_through_as_it_is() -> None:
    assert paced_in_pieces(tone(440, 1.0), 1.0, 0.5) == [tone(440, 1.0)[:RATE], tone(440, 1.0)[RATE:], b""]


def test_a_pace_fed_no_audio_gives_no_audio() -> None:
    assert paced_in_pieces(b"", 1.2, 0.4) == [b""]


def test_a_chain_in_pieces_gives_what_it_gives_whole() -> None:
    compressing = effects(SPEECH_COMPRESSION).started()
    sound = loud_then_soft()
    assert compressing.push(sound[:RATE]) + compressing.push(sound[RATE:]) + compressing.end() == processed(
        sound, SPEECH_COMPRESSION
    )


def test_the_compressor_narrows_the_gap_between_a_loud_and_a_soft_passage() -> None:
    compressed = processed(loud_then_soft(), SPEECH_COMPRESSION)
    assert gap_between_passages(compressed) < gap_between_passages(loud_then_soft()) - 6


def test_the_compressor_keeps_the_length_of_the_sound() -> None:
    assert duration(processed(loud_then_soft(), SPEECH_COMPRESSION), RATE) == pytest.approx(2.0, abs=0.05)


def test_the_effects_of_a_chain_are_applied_one_after_the_other() -> None:
    compressed = processed(loud_then_soft(), Speed(factor=1.25), SPEECH_COMPRESSION)
    assert duration(compressed, RATE) == pytest.approx(1.6, abs=0.05)


def test_an_empty_chain_keeps_the_sound_as_it_is() -> None:
    assert processed(tone(440, 1.0)) == tone(440, 1.0)


def test_the_fingerprint_is_the_chain_as_ffmpeg_takes_it() -> None:
    assert effects(Speed(factor=1.2)).fingerprint == "atempo=1.2"


def test_another_order_changes_the_fingerprint() -> None:
    assert (
        effects(Speed(factor=1.2), SPEECH_COMPRESSION).fingerprint
        != effects(SPEECH_COMPRESSION, Speed(factor=1.2)).fingerprint
    )


NORMAL = Loudness(target=-23.0)


def loudness(pcm: bytes) -> float:
    measured = loudness_of(pcm, rate=RATE)
    assert measured is not None
    return measured


def heard(chain: FfmpegEffects, pcm: bytes) -> list[bytes]:
    effect = chain.started()
    return [effect.push(pcm), effect.end()]


@pytest.mark.parametrize("amplitude", [500, 20000], ids=["a soft sound", "a loud sound"])
def test_a_whole_sound_is_brought_to_the_loudness_asked(amplitude: float) -> None:
    assert loudness(processed(tone(440, 2.0, amplitude), NORMAL)) == pytest.approx(-23.0, abs=0.2)


def test_the_loudness_comes_before_the_effects_listed_after_it() -> None:
    assert loudness(processed(tone(440, 2.0), NORMAL, Speed(factor=1.2))) == pytest.approx(-23.0, abs=0.5)


def test_a_sound_too_short_to_have_a_loudness_is_kept_as_it_is() -> None:
    assert processed(tone(440, 0.2), NORMAL) == tone(440, 0.2)


def test_the_first_sound_heard_comes_out_once_it_is_whole() -> None:
    assert heard(effects(NORMAL), tone(440, 2.0)) == [b"", processed(tone(440, 2.0), NORMAL)]


def pieces(chain: FfmpegEffects, *sounds: bytes) -> list[bytes]:
    effect = chain.started()
    return [*(effect.push(sound) for sound in sounds), effect.end()]


def test_a_first_sound_longer_than_three_seconds_comes_out_from_there() -> None:
    sound = tone(440, 3.0, 2000)
    assert [len(piece) for piece in pieces(effects(NORMAL), sound, sound, sound[:RATE])] == [
        len(sound),
        len(sound),
        RATE,
        0,
    ]


def test_a_first_sound_longer_than_three_seconds_is_brought_to_the_loudness_asked() -> None:
    sound = tone(440, 3.0, 2000)
    assert loudness(b"".join(pieces(effects(NORMAL), sound, sound))) == pytest.approx(-23.0, abs=0.2)


def test_a_silence_that_comes_first_is_let_through_until_there_is_a_sound_to_measure() -> None:
    silence, sound = bytes(RATE * 2 * 3), tone(440, 3.0, 2000)
    assert [loudness_of(piece, rate=RATE) for piece in pieces(effects(NORMAL), silence, sound)] == [
        None,
        pytest.approx(-23.0, abs=0.3),
        None,
    ]


def test_the_next_sound_heard_comes_out_as_it_arrives() -> None:
    chain = effects(NORMAL)
    _ = heard(chain, tone(440, 2.0))
    assert len(heard(chain, tone(440, 1.0))[0]) == len(tone(440, 1.0))


def test_the_next_sound_heard_keeps_the_gain_of_what_came_before_it() -> None:
    chain = effects(NORMAL)
    _ = heard(chain, tone(440, 2.0, 2000))
    softer = b"".join(heard(chain, tone(440, 1.0, 1000)))
    assert loudness(softer) == pytest.approx(-29.0, abs=0.3)


def test_a_sound_cut_before_its_end_still_counts_for_the_next_one() -> None:
    chain = effects(NORMAL)
    _ = chain.started().push(tone(440, 2.0))
    assert loudness(heard(chain, tone(440, 1.0))[0]) == pytest.approx(-23.0, abs=0.2)


def test_each_chain_hears_only_its_own_sounds() -> None:
    _ = heard(effects(NORMAL), tone(440, 2.0))
    assert heard(effects(NORMAL), tone(440, 1.0))[0] == b""


PIECES = [[], [RATE // 2], [100, RATE, RATE * 3], [1, 2, 3, 4, 5, RATE * 5]]


def noise(seconds: float, seed: int) -> bytes:
    return (np.random.default_rng(seed).standard_normal(round(RATE * seconds)) * 3000).astype(np.int16).tobytes()


def paced_in_cuts(pcm: bytes, factor: float, sizes: list[int]) -> bytes:
    paced = effects(Speed(factor=factor)).started()
    bounds = [0, *sorted(min(len(pcm) // 2, size) * 2 for size in sizes), len(pcm)]
    return b"".join([*(paced.push(pcm[start:end]) for start, end in pairwise(bounds)), paced.end()])


@pytest.mark.parametrize("seconds", [0.25, 1.5, 6.0])
@pytest.mark.parametrize("factor", [0.5, 0.8, 1.25, 2.0])
def test_the_stretched_audio_lasts_its_duration_divided_by_the_pace(seconds: float, factor: float) -> None:
    pcm = noise(seconds, 7)
    assert abs(duration(stretch(pcm, factor), RATE) - duration(pcm, RATE) / factor) <= 0.1


@pytest.mark.parametrize("sizes", PIECES)
@pytest.mark.parametrize("factor", [0.5, 1.2, 2.0])
def test_audio_paced_in_cuts_lasts_as_long_as_audio_paced_whole(factor: float, sizes: list[int]) -> None:
    pcm = noise(3.0, 11)
    assert abs(duration(paced_in_cuts(pcm, factor, sizes), RATE) - duration(stretch(pcm, factor), RATE)) <= 0.1
