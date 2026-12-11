from pathlib import Path

import pytest
from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.implementation.disk.phones import PhonesFile, phones_file

PHONE = Phone(id="3f2a", name="Marc's phone", public_key=bytes(range(256)), suites=frozenset({1, 2}))


def test_the_phones_kept_are_read_again(tmp_path: Path) -> None:
    PhonesFile(tmp_path / "livekit" / "phones.json").save((PHONE,))
    assert PhonesFile(tmp_path / "livekit" / "phones.json").load() == (PHONE,)


def test_no_phone_is_paired_before_the_first(tmp_path: Path) -> None:
    assert PhonesFile(tmp_path / "phones.json").load() == ()


def test_the_phones_are_readable_by_their_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "phones.json"
    PhonesFile(path).save((PHONE,))
    assert path.stat().st_mode & 0o777 == 0o600


def test_saving_leaves_no_draft_behind(tmp_path: Path) -> None:
    PhonesFile(tmp_path / "phones.json").save((PHONE,))
    assert [path.name for path in tmp_path.iterdir()] == ["phones.json"]


@pytest.mark.parametrize("text", ["", "{}", '{"phones": [{"id": "1"}]}', '{"phones": [], "more": 1}'])
def test_a_file_that_is_not_one_of_phones_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "phones.json"
    _ = path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="validation error"):
        _ = PhonesFile(path).load()


def test_the_file_asked_for_is_the_one_used(tmp_path: Path) -> None:
    assert phones_file(tmp_path / "phones.json") == PhonesFile(tmp_path / "phones.json")


def test_the_file_is_kept_with_the_state_of_the_bridge_by_default() -> None:
    assert phones_file(None).path.parts[-3:] == ("aican", "livekit", "phones.json")
