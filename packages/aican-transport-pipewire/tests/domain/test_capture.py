from functools import reduce

from aican_transport.received import Frame
from aican_transport_pipewire.domain.capture import MICROPHONE, NOTHING_CAPTURED, Capture, framed

TEN_MS = bytes(960)

type Fed = tuple[Capture, list[Frame | None]]


def frame(position: int, at: float = 0.0, pcm: bytes = TEN_MS) -> Frame:
    return Frame(pcm=pcm, at=at, position=position, speaker=MICROPHONE)


def captured(samples: int, position: int, at: float) -> tuple[bytes, int, float]:
    return bytes(samples * 2), position, at


def _fed(before: Fed, piece: tuple[bytes, int, float]) -> Fed:
    pcm, position, at = piece
    capture, frame = framed(before[0], pcm, position=position, at=at, rate=48_000)
    return capture, [*before[1], frame]


def fed(*pieces: tuple[bytes, int, float]) -> list[Frame | None]:
    nothing: Fed = (NOTHING_CAPTURED, [])
    return reduce(_fed, pieces, nothing)[1]


def test_periods_are_cut_into_whole_blocks_dated_from_their_first_sample() -> None:
    assert fed(captured(256, 0, 1.0), captured(256, 256, 2.0)) == [None, frame(0, at=2.0 - 256 / 48_000)]


def test_what_is_left_of_a_period_starts_the_next_frame() -> None:
    assert fed(captured(512, 0, 1.0), captured(448, 512, 2.0))[1] == frame(480, at=2.0 - 32 / 48_000)


def test_a_gap_drops_the_samples_held_and_shows_in_the_position() -> None:
    assert fed(captured(256, 0, 1.0), captured(480, 1024, 2.0))[1] == frame(1024, at=2.0)


def test_a_period_shorter_than_a_block_is_held() -> None:
    assert framed(NOTHING_CAPTURED, bytes(512), position=0, at=1.0, rate=48_000) == (
        Capture(pcm=bytes(512), position=0),
        None,
    )


def test_what_is_held_follows_the_frame_cut() -> None:
    held, _ = framed(NOTHING_CAPTURED, TEN_MS + b"\x01\x00", position=0, at=1.0, rate=48_000)
    assert held == Capture(pcm=b"\x01\x00", position=480)


def test_the_samples_held_come_first_in_the_next_frame() -> None:
    _, frame = framed(Capture(pcm=b"\x01\x00", position=0), bytes(958), position=1, at=1.0, rate=48_000)
    assert frame is not None
    assert frame.pcm == b"\x01\x00" + bytes(958)


def test_a_frame_is_dated_by_the_rate() -> None:
    _, frame = framed(Capture(pcm=bytes(480), position=0), TEN_MS, position=240, at=1.0, rate=240)
    assert frame is not None
    assert frame.at == 0.0


def test_the_microphone_is_the_speaker() -> None:
    assert (MICROPHONE.id, MICROPHONE.name) == ("microphone", "Microphone")
