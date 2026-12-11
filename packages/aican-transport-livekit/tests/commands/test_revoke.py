from dataclasses import replace
from pathlib import Path

import pytest
from aican_kernel.commands import Done, Failed
from aican_transport_livekit.commands.revoke import revoke
from aican_transport_livekit.domain.envelope import Phone
from aican_transport_livekit.implementation.disk.phones import PhonesFile

pytestmark = pytest.mark.anyio

PHONE = Phone(id="3f2a", name="Marc's phone", public_key=b"public", suites=frozenset({1}))
OTHER = replace(PHONE, id="77")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    PhonesFile(tmp_path / "phones.json").save((PHONE, OTHER))
    return tmp_path / "phones.json"


@pytest.fixture
def unreadable(tmp_path: Path) -> Path:
    _ = (tmp_path / "unreadable.json").write_text("{}", encoding="utf-8")
    return tmp_path / "unreadable.json"


async def revoking(path: Path, *ids: str) -> Done | Failed:
    section = {"url": "wss://livekit.example.org", "api_key": "aican", "api_secret": "s" * 32, "phones": path}
    return await revoke.run({"transport": section}, {"phones": ids})


async def test_a_phone_revoked_is_no_longer_paired(path: Path) -> None:
    _ = await revoking(path, "3f2a")
    assert PhonesFile(path).load() == (OTHER,)


async def test_a_phone_revoked_is_said_with_what_is_left_to_do(path: Path) -> None:
    assert await revoking(path, "3f2a") == Done(
        lines=(
            "revoked 3f2a  Marc's phone",
            "a call under way goes on with its key: restart the bridge to end it",
        )
    )


async def test_an_unknown_phone_is_refused(path: Path) -> None:
    assert await revoking(path, "3f2a", "99") == Failed(message="no phone is paired as 99: nothing is revoked")


async def test_nothing_is_revoked_with_an_unknown_phone(path: Path) -> None:
    _ = await revoking(path, "3f2a", "99")
    assert PhonesFile(path).load() == (PHONE, OTHER)


async def test_a_file_that_cannot_be_read_fails(unreadable: Path) -> None:
    assert isinstance(await revoking(unreadable, "3f2a"), Failed)


def test_the_phones_to_revoke_are_required() -> None:
    assert [(each.name, each.positional, each.many, each.required) for each in revoke.parameters] == [
        ("phones", True, True, True)
    ]
