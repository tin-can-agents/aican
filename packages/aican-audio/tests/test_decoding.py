import base64
import socket
import threading
import wave
from collections.abc import Iterator
from dataclasses import dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
from aican_audio.decoding import StreamDecoder, certificates, decode_audio
from aican_audio.pcm import duration

RATE = 48000
DAMAGED = base64.b64decode(
    """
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
aT2yNhY3TTekByjz2BxkiJnTBsl56dxiEDBm6bjGbjgu5h9gnEYgcPGQWmh0GRIMtpgaWyFhBiUppsRg+iumdxYyZ0YrphCAzHzm
//sSxFQDxFwfLA17ImiUg+SBr2hNbK5tHG/SCl3UtiTJkjOGzZsjydTEDGUNybOY29xhjD0BXIwRVOmTWGkymQIsupQmUaCokxCI
1d8wghVDPhrcM8gVQwiwZT4yNhg20TcqBSjr2Bxk//sQxFoDxFwfLA17ImiTg+TBr2hNiZmzhsGp4/Bh+DSm3/rObZwzJh2guCXk
hMGUVmnxGTHMFlwNY2FAxi0ZrLhhEimmgNU6Z94pphHAxH3mbLJsIG3eBk3UtiTJkjNHTXuDvfzD1G3/+xLEX4PEWB8sDXsiaJQD
5MGvaE0NtLeI2pRqDDmBjCOQoXMyoNRhMoPYNLQlAQAD3swMBAILAGmAIQnCfwG1B3GOgjGGQFAQEjAwCjAwAl2cRgAASS220Wi0
WiAAAAAaN9QBSwrg9uL/+xDEZYPEXB8sDXsiaJQD5MGvaE0jTXicnIxzqb6kCoSyT3gSDqEAs2P8d5Cjvg857f/LzSjic06L//Pv
EBBoz0pVFmABwAaDqPUI6GCcKmOU0TpcVMcyiuwgQU2Cm4gvhTwo7xXQX//7EsRrA8RYHywNeyJolAPkwa9oTeJMQU1FMy4xMDCq
qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqr/+///
EMRxAAScHTq10AApDZEuNx6wAqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq//sSxGYDxLQm/BzxAAgAADSAAAAEqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
"""
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AudioUnreadable:
    reason: str


def unreadable(reason: str, /) -> AudioUnreadable:
    return AudioUnreadable(reason=reason)


def damaged(path: Path) -> Path:
    _ = path.write_bytes(DAMAGED)
    return path


def written(path: Path, rate: int, seconds: float) -> Path:
    samples = (np.sin(np.linspace(0, 440 * 2 * np.pi * seconds, int(rate * seconds))) * 16000).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(np.repeat(samples, 2).tobytes())
    return path


def pcm_of(frame: bytes | AudioUnreadable) -> bytes:
    assert isinstance(frame, bytes)
    return frame


def decoded(path: Path) -> bytes:
    return b"".join(pcm_of(frame) for frame in decode_audio(str(path), RATE, unreadable))


def last_frame(path: Path) -> bytes | AudioUnreadable:
    return list(decode_audio(str(path), RATE, unreadable))[-1]


def reason_of(frame: bytes | AudioUnreadable) -> str:
    assert isinstance(frame, AudioUnreadable)
    return frame.reason


def test_a_file_is_decoded_as_mono_pcm_at_the_rate_asked(tmp_path: Path) -> None:
    pcm = decoded(written(tmp_path / "music.wav", 44100, 1.0))
    assert len(pcm) / 2 == pytest.approx(RATE, rel=0.01)


def test_a_file_is_decoded_from_the_moment_asked(tmp_path: Path) -> None:
    path = str(written(tmp_path / "music.wav", 44100, 3.0))
    pcm = b"".join(pcm_of(frame) for frame in decode_audio(path, RATE, unreadable, start=2.0))
    assert duration(pcm, RATE) == pytest.approx(1.0, abs=0.1)


def test_a_file_is_decoded_from_the_moment_asked_after_its_damaged_start(tmp_path: Path) -> None:
    path = str(damaged(tmp_path / "damaged.mp3"))
    pcm = b"".join(pcm_of(frame) for frame in decode_audio(path, RATE, unreadable, start=0.5))
    assert 0.3 < duration(pcm, RATE) < 0.7


def test_a_file_is_decoded_frame_by_frame(tmp_path: Path) -> None:
    frames = list(decode_audio(str(written(tmp_path / "music.wav", 44100, 1.0)), RATE, unreadable))
    assert len(frames) > 1


def test_a_missing_file_is_unreadable_only_when_its_first_frame_is_asked(tmp_path: Path) -> None:
    frames = decode_audio(str(tmp_path / "missing.wav"), RATE, unreadable)
    assert isinstance(next(frames), AudioUnreadable)


def test_a_damaged_frame_is_skipped_and_the_rest_of_the_file_is_decoded(tmp_path: Path) -> None:
    assert duration(decoded(damaged(tmp_path / "damaged.mp3")), RATE) > 0.95


def not_audio(path: Path) -> Path:
    _ = path.write_text("not audio", encoding="utf-8")
    return path


def test_a_file_that_is_not_audio_ends_its_frames_as_unreadable(tmp_path: Path) -> None:
    assert isinstance(last_frame(not_audio(tmp_path / "notes.mp3")), AudioUnreadable)


def test_an_unreadable_file_says_what_ffmpeg_found(tmp_path: Path) -> None:
    assert "Invalid data found when processing input" in reason_of(last_frame(not_audio(tmp_path / "notes.mp3")))


def test_a_stream_that_cannot_be_reached_ends_its_frames_as_unreadable() -> None:
    assert isinstance(list(decode_audio("http://127.0.0.1:9/radio.mp3", RATE, unreadable))[-1], AudioUnreadable)


POLL = 0.005


@pytest.fixture
def served(tmp_path: Path) -> Iterator[str]:
    _ = written(tmp_path / "radio.wav", 44100, 1.0)
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": POLL}, daemon=True)
        thread.start()
        yield f"http://127.0.0.1:{server.server_address[1]}/radio.wav"
        server.shutdown()


@pytest.fixture
def silent_server() -> Iterator[str]:
    with socket.create_server(("127.0.0.1", 0)) as listening:
        yield f"http://127.0.0.1:{listening.getsockname()[1]}/radio.mp3"


def test_a_stream_is_decoded_as_mono_pcm_at_the_rate_asked(served: str) -> None:
    pcm = b"".join(pcm_of(frame) for frame in StreamDecoder(timeout=5.0, unreadable=unreadable)(served, RATE))
    assert len(pcm) / 2 == pytest.approx(RATE, rel=0.01)


def test_a_stream_that_never_answers_ends_as_unreadable_once_its_timeout_has_passed(silent_server: str) -> None:
    assert isinstance(
        list(StreamDecoder(timeout=0.02, unreadable=unreadable)(silent_server, RATE))[-1], AudioUnreadable
    )


def test_a_stream_that_cannot_be_reached_ends_as_unreadable_too() -> None:
    assert isinstance(
        list(StreamDecoder(timeout=5.0, unreadable=unreadable)("http://127.0.0.1:9/radio.mp3", RATE))[-1],
        AudioUnreadable,
    )


@pytest.mark.parametrize("rate", [8000, 22050, 48000, 96000])
@pytest.mark.parametrize("seconds", [0.05, 1.7])
def test_the_decoded_audio_lasts_as_long_as_the_file(tmp_path: Path, rate: int, seconds: float) -> None:
    assert abs(duration(decoded(written(tmp_path / "music.wav", rate, seconds)), RATE) - seconds) <= 0.01


def test_a_stream_checks_the_certificate_of_a_server_against_a_file_that_is_there() -> None:
    assert Path(certificates()["ca_file"]).is_file()
