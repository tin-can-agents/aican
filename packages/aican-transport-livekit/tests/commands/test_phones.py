from pathlib import Path

import pytest
from aican_kernel.commands import Done, Failed
from aican_transport_livekit.commands.phones import phones
from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.implementation.disk.phones import PhonesFile

pytestmark = pytest.mark.anyio

PHONE = Phone(id="3f2a", name="Marc's phone", public_key=b"public", suites=frozenset({1}))


async def listed(path: Path) -> Done | Failed:
    section = {"url": "wss://livekit.example.org", "api_key": "aican", "api_secret": "s" * 32, "phones": path}
    return await phones.run({"transport": section}, {})


async def test_the_phones_paired_are_listed(tmp_path: Path) -> None:
    PhonesFile(tmp_path / "phones.json").save((PHONE,))
    assert await listed(tmp_path / "phones.json") == Done(lines=("3f2a  Marc's phone",))


async def test_no_phone_paired_is_said(tmp_path: Path) -> None:
    assert await listed(tmp_path / "phones.json") == Done(lines=("no phone is paired",))


async def test_a_file_that_cannot_be_read_fails(tmp_path: Path) -> None:
    _ = (tmp_path / "phones.json").write_text("{}", encoding="utf-8")
    assert isinstance(await listed(tmp_path / "phones.json"), Failed)


def test_the_command_is_named_phones() -> None:
    assert phones.name == "phones"
