from aican_testing.samples import RATE, WIDTH, chunks, silence, tone


def test_a_second_of_tone_is_a_second_of_samples_that_are_not_all_empty() -> None:
    assert (len(tone(1.0)), set(tone(1.0)) != {0}) == (RATE * WIDTH, True)


def test_a_second_of_silence_is_a_second_of_empty_samples() -> None:
    assert (len(silence(1.0)), set(silence(1.0))) == (RATE * WIDTH, {0})


def test_a_sound_is_cut_into_whole_packets_and_the_rest_is_dropped() -> None:
    assert [len(each) for each in chunks(bytes(RATE * WIDTH + 7), 0.5)] == [RATE * WIDTH // 2] * 2
