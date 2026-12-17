import stat
from pathlib import Path
from typing import Final

from aican.configuration.settings_file import naming_the_transport, transport_written

COMMENTED: Final = """# the settings of the bridge

[assistant.acp]
command = "agent"  # the agent it launches

[transport]
# the transport of every session
adapter = "mumble"   # until a person chooses another
allowed = [
    "mumble",
    "loopback",
]

[transport.mumble]
host = "voice.example.org"  # the server
"""

LOOPBACK: Final = """# the settings of the bridge

[assistant.acp]
command = "agent"  # the agent it launches

[transport]
# the transport of every session
adapter = "loopback"   # until a person chooses another
allowed = [
    "mumble",
    "loopback",
]

[transport.mumble]
host = "voice.example.org"  # the server
"""

ONLY_TABLES: Final = """[assistant.acp]
command = "agent"

[transport.mumble]
host = "voice.example.org"
"""


def written(path: Path, document: str, mode: int) -> Path:
    _ = path.write_text(document, encoding="utf-8")
    path.chmod(mode)
    transport_written(path, "loopback")
    return path


def test_only_the_adapter_of_the_transport_changes_in_a_commented_file() -> None:
    assert naming_the_transport(COMMENTED, "loopback") == LOOPBACK


def test_a_file_without_a_transport_table_gains_one() -> None:
    assert naming_the_transport('[assistant.acp]\ncommand = "agent"\n', "loopback") == (
        '[assistant.acp]\ncommand = "agent"\n\n[transport]\nadapter = "loopback"\n'
    )


def test_a_transport_named_only_by_its_sub_tables_gains_its_adapter_before_them() -> None:
    assert naming_the_transport(ONLY_TABLES, "loopback") == (
        '[assistant.acp]\ncommand = "agent"\n\n[transport]\nadapter = "loopback"\n\n'
        '[transport.mumble]\nhost = "voice.example.org"\n'
    )


def test_an_inline_transport_keeps_its_shape() -> None:
    assert naming_the_transport('transport = { adapter = "mumble" }\n', "loopback") == (
        'transport = { adapter = "loopback" }\n'
    )


def test_the_file_is_written_with_the_transport_named(tmp_path: Path) -> None:
    path = written(tmp_path / "config.toml", COMMENTED, 0o600)
    assert path.read_text(encoding="utf-8") == LOOPBACK


def test_a_file_only_its_owner_reads_stays_so(tmp_path: Path) -> None:
    path = written(tmp_path / "config.toml", COMMENTED, 0o600)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_a_file_others_may_read_keeps_its_mode(tmp_path: Path) -> None:
    path = written(tmp_path / "config.toml", COMMENTED, 0o640)
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


def test_no_draft_is_left_beside_the_file(tmp_path: Path) -> None:
    _ = written(tmp_path / "config.toml", COMMENTED, 0o600)
    assert sorted(each.name for each in tmp_path.iterdir()) == ["config.toml"]


def test_a_missing_file_is_created_for_its_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "aican" / "config.toml"
    transport_written(path, "loopback")
    assert (path.read_text(encoding="utf-8"), stat.S_IMODE(path.stat().st_mode)) == (
        '[transport]\nadapter = "loopback"\n',
        0o600,
    )


def test_a_linked_file_is_written_through_its_link(tmp_path: Path) -> None:
    target = tmp_path / "kept.toml"
    _ = target.write_text(COMMENTED, encoding="utf-8")
    link = tmp_path / "config.toml"
    link.symlink_to(target)
    transport_written(link, "loopback")
    assert (link.is_symlink(), target.read_text(encoding="utf-8")) == (True, LOOPBACK)
