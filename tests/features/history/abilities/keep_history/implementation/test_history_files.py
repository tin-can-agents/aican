import os
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anyio
import pytest

from aican.features.history.abilities.keep_history.domain.message import Message, line_of
from aican.features.history.abilities.keep_history.implementation.history_files import HistoryFiles, HistoryOff, cleared

pytestmark = pytest.mark.anyio

NOW = datetime.now(tz=UTC)
WEEK_AGO = NOW - timedelta(days=7)


def line(text: str, at: datetime = NOW) -> str:
    return line_of(Message(conversation="c", directory="/work", at=at, params={"text": text}))


OLD = line("old", NOW - timedelta(days=8))


async def lines_of(files: HistoryFiles) -> list[str]:
    return list(await files.read("c"))


async def kept(directory: Path, *lines: str, conversation: str = "c") -> HistoryFiles:
    files = HistoryFiles(directory)
    for each in lines:
        await files.keep(conversation, each)
    return files


async def purged(directory: Path, *lines: str) -> HistoryFiles:
    files = await kept(directory, *lines)
    await files.purge(WEEK_AGO)
    return files


def aged(path: Path, days: int) -> None:
    moment = (NOW - timedelta(days=days)).timestamp()
    os.utime(path, (moment, moment))


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def names(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


async def test_the_messages_of_a_conversation_are_read_back_in_order(tmp_path: Path) -> None:
    assert await lines_of(await kept(tmp_path, "one", "déjà", "three")) == ["one", "déjà", "three"]


async def test_a_separator_of_lines_within_a_message_does_not_cut_it(tmp_path: Path) -> None:
    assert await lines_of(await kept(tmp_path, "one\u2028two\x85three")) == ["one\u2028two\x85three"]


async def test_each_conversation_has_its_file(tmp_path: Path) -> None:
    _ = await kept(tmp_path, "one", conversation="first")
    _ = await kept(tmp_path, "two", conversation="second")
    assert names(tmp_path) == ["first.jsonl", "second.jsonl"]


async def test_a_conversation_whose_name_is_a_path_stays_in_the_directory(tmp_path: Path) -> None:
    _ = await kept(tmp_path / "history", "one", conversation="../escaped")
    assert names(tmp_path) == ["history"]


async def test_a_conversation_is_listed_under_the_name_the_agent_gave_it(tmp_path: Path) -> None:
    files = await kept(tmp_path, "one", conversation="../escaped")
    assert [each.name for each in await files.conversations()] == ["../escaped"]


async def test_a_conversation_whose_name_is_not_unicode_is_kept(tmp_path: Path) -> None:
    _ = await kept(tmp_path, "one", conversation="\ud800")
    assert len(names(tmp_path)) == 1


async def test_an_unknown_conversation_has_nothing_to_read(tmp_path: Path) -> None:
    assert await lines_of(HistoryFiles(tmp_path)) == []


async def test_the_conversations_are_listed_from_the_oldest(tmp_path: Path) -> None:
    _ = await kept(tmp_path, "one", conversation="a")
    files = await kept(tmp_path, "two", conversation="b")
    aged(tmp_path / "b.jsonl", 2)
    assert [each.name for each in await files.conversations()] == ["b", "a"]


async def test_a_conversation_is_listed_with_the_folder_of_its_last_message(tmp_path: Path) -> None:
    files = await kept(tmp_path, line("one").replace("/work", "/before"), line("two"))
    assert [each.directory for each in await files.conversations()] == ["/work"]


async def test_a_conversation_that_tells_no_folder_is_listed_without_one(tmp_path: Path) -> None:
    files = await kept(tmp_path, '{"params": {"_meta": {}}}')
    assert [each.directory for each in await files.conversations()] == [None]


async def test_a_conversation_left_empty_is_listed_without_a_folder(tmp_path: Path) -> None:
    await anyio.Path(tmp_path / "c.jsonl").touch()
    assert [each.directory for each in await HistoryFiles(tmp_path).conversations()] == [None]


async def test_a_history_never_written_is_not_created_by_its_purge(tmp_path: Path) -> None:
    await HistoryFiles(tmp_path / "history").purge(WEEK_AGO)
    assert names(tmp_path) == []


async def off(directory: Path) -> HistoryOff:
    return HistoryOff(await kept(directory, OLD, line("recent")))


async def test_a_history_turned_off_writes_nothing(tmp_path: Path) -> None:
    await HistoryOff(HistoryFiles(tmp_path / "history")).keep("c", "one")
    assert names(tmp_path) == []


async def test_a_history_turned_off_tells_no_conversation_it_kept_before(tmp_path: Path) -> None:
    history = await off(tmp_path)
    assert (await history.conversations(), await history.read("c")) == ((), ())


async def test_a_history_turned_off_still_deletes_what_is_old(tmp_path: Path) -> None:
    history = await off(tmp_path)
    await history.purge(WEEK_AGO)
    assert await lines_of(history.files) == [line("recent")]


async def test_a_history_never_written_lists_no_conversation(tmp_path: Path) -> None:
    assert await HistoryFiles(tmp_path / "history").conversations() == ()


async def test_the_files_are_readable_by_their_owner_only(tmp_path: Path) -> None:
    _ = await kept(tmp_path / "history", "one")
    assert (mode(tmp_path / "history"), mode(tmp_path / "history" / "c.jsonl")) == (0o700, 0o600)


async def test_a_directory_left_open_to_others_is_closed_to_them(tmp_path: Path) -> None:
    await anyio.Path(tmp_path / "history").mkdir(mode=0o755)
    _ = await purged(tmp_path / "history")
    assert mode(tmp_path / "history") == 0o700


async def test_a_conversation_that_ended_before_the_days_kept_is_deleted(tmp_path: Path) -> None:
    files = await kept(tmp_path, OLD)
    aged(tmp_path / "c.jsonl", 8)
    await files.purge(WEEK_AGO)
    assert names(tmp_path) == []


async def test_a_conversation_that_goes_on_loses_its_old_messages_only(tmp_path: Path) -> None:
    assert await lines_of(await purged(tmp_path, OLD, line("recent"))) == [line("recent")]


async def test_a_conversation_that_lost_its_old_messages_stays_private(tmp_path: Path) -> None:
    _ = await purged(tmp_path, OLD, line("recent"))
    assert mode(tmp_path / "c.jsonl") == 0o600


async def test_a_conversation_that_lost_its_old_messages_keeps_its_moment(tmp_path: Path) -> None:
    files = await kept(tmp_path, OLD, line("recent"))
    aged(tmp_path / "c.jsonl", 2)
    await files.purge(WEEK_AGO)
    assert (tmp_path / "c.jsonl").stat().st_mtime == pytest.approx((NOW - timedelta(days=2)).timestamp())


async def test_a_recent_conversation_keeps_all_its_messages(tmp_path: Path) -> None:
    assert await lines_of(await purged(tmp_path, line("one"), line("two"))) == [line("one"), line("two")]


@pytest.mark.parametrize(
    "broken",
    ["{", '"text"', "{}", '{"params": {"_meta": {"aican/at": "soon"}}}', '{"params": {"_meta": {"aican/at": 1}}}'],
)
async def test_a_line_that_tells_no_moment_goes_with_the_old_ones(tmp_path: Path, broken: str) -> None:
    assert await lines_of(await purged(tmp_path, broken, line("recent"))) == [line("recent")]


async def test_a_rewriting_cut_short_leaves_nothing_behind(tmp_path: Path) -> None:
    _ = await anyio.Path(tmp_path / "tmp1.draft").write_text("private", encoding="utf-8")
    _ = await purged(tmp_path)
    assert names(tmp_path) == []


async def test_clearing_deletes_every_conversation(tmp_path: Path) -> None:
    _ = await kept(tmp_path, "one", conversation="a")
    _ = await kept(tmp_path, "two", conversation="b")
    _ = await anyio.Path(tmp_path / "tmp1.draft").write_text("private", encoding="utf-8")
    assert (cleared(tmp_path), names(tmp_path)) == (2, [])


def test_clearing_a_history_never_written_creates_nothing(tmp_path: Path) -> None:
    assert (cleared(tmp_path / "history"), names(tmp_path)) == (0, [])


async def test_a_conversation_cleared_while_it_goes_on_starts_a_new_file(tmp_path: Path) -> None:
    files = await kept(tmp_path, "one")
    _ = cleared(tmp_path)
    await files.keep("c", "two")
    assert await lines_of(files) == ["two"]
