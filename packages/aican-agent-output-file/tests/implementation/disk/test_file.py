import stat
from pathlib import Path

import anyio
import pytest
from aican_agent_output_file.implementation.disk.file import AppendedFile
from aican_testing.agent_output_conformance import ScriptedFeed

pytestmark = pytest.mark.anyio


async def followed(path: Path, *live: str) -> str:
    await AppendedFile(path).follow(ScriptedFeed(past=(), coming=live))
    return await anyio.Path(path).read_text(encoding="utf-8")


async def test_each_message_takes_a_line_in_order(tmp_path: Path) -> None:
    assert await followed(tmp_path / "said", "one", "déjà") == "one\ndéjà\n"


async def test_what_the_file_held_is_kept(tmp_path: Path) -> None:
    _ = await followed(tmp_path / "said", "one")
    assert await followed(tmp_path / "said", "two") == "one\ntwo\n"


async def test_the_file_is_readable_by_its_owner_only(tmp_path: Path) -> None:
    _ = await followed(tmp_path / "said", "one")
    assert stat.S_IMODE((await anyio.Path(tmp_path / "said").stat()).st_mode) == 0o600
