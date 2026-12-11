import stat
from datetime import UTC, datetime
from pathlib import Path

import anyio
import pytest
from aican_audio.wav import decode
from aican_recording.ports import Sound, Stream, Take, Takes
from aican_recording_files.domain.laying import file_name
from aican_recording_files.implementation.disk.wav_files import WavFiles

TWENTY_MS = b"\x01\x00" * 960


def on_the_wall(at: float) -> datetime:
    return datetime.fromtimestamp(1_790_000_000 + at, tz=UTC)


pytestmark = pytest.mark.anyio


def take_of(*moments: float) -> Take:
    return Take(stream=Stream.HEARD, start=moments[0], sounds=tuple(Sound(pcm=TWENTY_MS, at=at) for at in moments))


async def kept_in(directory: Path, take: Take, kept: int | None = None) -> Path:
    takes: Takes = WavFiles(
        directory=directory, streams=frozenset({Stream.HEARD}), jitter=0.06, wall=on_the_wall, kept=kept
    )
    await takes.keep(take)
    return directory / file_name(take, on_the_wall(take.start))


async def test_a_kept_take_is_a_wav_of_its_audio(tmp_path: Path) -> None:
    path = await kept_in(tmp_path, take_of(1.0))
    assert decode(await anyio.Path(path).read_bytes(), rate=48000) == TWENTY_MS


async def test_a_kept_take_holds_the_silence_between_its_sounds(tmp_path: Path) -> None:
    path = await kept_in(tmp_path, take_of(1.0, 1.5))
    assert decode(await anyio.Path(path).read_bytes(), rate=48000) == TWENTY_MS + bytes(2 * 23040) + TWENTY_MS


async def test_a_kept_take_is_filed_under_its_date_in_a_folder_made_for_it(tmp_path: Path) -> None:
    path = await kept_in(tmp_path / "recordings", take_of(1.0))
    assert await anyio.Path(path).exists()


async def test_a_kept_take_is_logged_with_its_length_and_longest_gap(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    path = await kept_in(tmp_path, take_of(1.0, 1.25))
    assert f"kept {path.name}: 0.3 s, longest gap 250 ms" in caplog.text


async def folders_after_a_take_kept_beside(tmp_path: Path, *folders: str) -> list[str]:
    for folder in folders:
        await anyio.Path(tmp_path / folder).mkdir()
    _ = await kept_in(tmp_path, take_of(1.0), kept=2)
    return sorted([path.name async for path in anyio.Path(tmp_path).iterdir()])


async def test_keeping_a_take_deletes_the_days_beyond_the_retention(tmp_path: Path) -> None:
    assert await folders_after_a_take_kept_beside(tmp_path, "2026-01-01", "2026-01-02", "2026-01-03") == [
        "2026-01-03",
        f"{on_the_wall(1.0):%Y-%m-%d}",
    ]


async def test_keeping_a_take_leaves_what_is_not_a_day_of_recordings(tmp_path: Path) -> None:
    assert "notes" in await folders_after_a_take_kept_beside(tmp_path, "notes", "2026-01-01", "2026-01-02")


async def test_an_expired_day_is_deleted_with_its_takes(tmp_path: Path) -> None:
    await anyio.Path(tmp_path / "2026-01-01").mkdir()
    _ = await anyio.Path(tmp_path / "2026-01-01" / "070509.120-heard.wav").write_bytes(b"")
    _ = await kept_in(tmp_path, take_of(1.0), kept=1)
    assert not await anyio.Path(tmp_path / "2026-01-01").exists()


async def test_the_folder_of_the_recordings_is_readable_by_its_owner_only(tmp_path: Path) -> None:
    _ = await kept_in(tmp_path / "recordings", take_of(1.0))
    assert stat.S_IMODE((await anyio.Path(tmp_path / "recordings").stat()).st_mode) == 0o700


async def test_the_folder_of_a_day_is_readable_by_its_owner_only(tmp_path: Path) -> None:
    path = await kept_in(tmp_path, take_of(1.0))
    assert stat.S_IMODE((await anyio.Path(path.parent).stat()).st_mode) == 0o700
