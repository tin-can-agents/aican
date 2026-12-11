import ast
from collections import Counter
from importlib.metadata import Distribution, EntryPoint, distributions
from pathlib import Path
from typing import Final

from tests.architecture.test_workspace import COMMANDS, LAUNCHES, adapter_members

ROOT: Final = Path(__file__).parents[2]
PACKAGES: Final = ROOT / "packages"
GROUP_PREFIX: Final = "aican."


def _group_entries() -> list[tuple[Distribution, EntryPoint]]:
    return sorted(
        (
            (distribution, entry)
            for distribution in distributions()
            for entry in distribution.entry_points
            if entry.group.startswith(GROUP_PREFIX)
        ),
        key=lambda pair: (pair[1].group, pair[1].name, pair[0].name),
    )


def _entries() -> list[EntryPoint]:
    return [entry for _, entry in _group_entries()]


def _port(group: str) -> str:
    plural = group.removeprefix(GROUP_PREFIX)
    return plural.removesuffix("es" if plural.endswith("ches") else "s")


def _repeated() -> list[tuple[str, str]]:
    counted = Counter((entry.group, entry.name) for entry in _entries())
    return sorted(key for key, count in counted.items() if count > 1)


def _conformance(group: str) -> str:
    return f"{_port(group).title().replace('_', '')}Conformance"


def _test_sources(distribution: Distribution) -> list[Path]:
    return sorted((PACKAGES / distribution.name / "tests").rglob("test_*.py"))


def _class_bases(path: Path) -> list[tuple[str, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        (ast.unparse(base), ast.unparse(node))
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for base in node.bases
    ]


def _runs_its_conformance(distribution: Distribution, entry: EntryPoint) -> bool:
    return any(
        base == _conformance(entry.group) and entry.attr in body
        for path in _test_sources(distribution)
        for base, body in _class_bases(path)
    )


def _without_conformance() -> list[str]:
    return [
        f"{distribution.name}: {entry.group} {entry.name}"
        for distribution, entry in _group_entries()
        if entry.group != COMMANDS and not _runs_its_conformance(distribution, entry)
    ]


def _identifier(name: str) -> str:
    return name.replace("-", "_")


def _command_prefix(adapter: str, contract: str) -> str:
    port = _identifier(contract.removeprefix("aican-"))
    return f"{port}.{_identifier(adapter.removeprefix(f'{contract}-'))}."


def _command_prefixes() -> dict[str, str]:
    return {adapter.name: _command_prefix(adapter.name, contract.name) for adapter, contract in adapter_members()}


def _misplaced_command(package: str, entry: EntryPoint, prefixes: dict[str, str]) -> bool:
    prefix = prefixes.get(package)
    return (
        prefix is None
        or not entry.name.startswith(prefix)
        or not entry.module.startswith(f"{_identifier(package)}.commands.")
    )


def _misplaced_commands(entries: list[tuple[str, EntryPoint]], prefixes: dict[str, str]) -> list[str]:
    return [
        f"{package}: {entry.name} = {entry.value}"
        for package, entry in entries
        if entry.group == COMMANDS and _misplaced_command(package, entry, prefixes)
    ]


def _misplaced_launch(package: str, entry: EntryPoint, prefixes: dict[str, str]) -> bool:
    return f"{entry.name}." != prefixes.get(package) or entry.module != f"{_identifier(package)}.adapter"


def _misplaced_launches(entries: list[tuple[str, EntryPoint]], prefixes: dict[str, str]) -> list[str]:
    return [
        f"{package}: {entry.name} = {entry.value}"
        for package, entry in entries
        if entry.group == LAUNCHES and _misplaced_launch(package, entry, prefixes)
    ]


def _registered() -> list[tuple[str, EntryPoint]]:
    return [(distribution.name, entry) for distribution, entry in _group_entries()]


def _command(name: str, value: str) -> list[tuple[str, EntryPoint]]:
    return [("aican-audio-source-file", EntryPoint(name=name, value=value, group=COMMANDS))]


def _launch(name: str, value: str) -> list[tuple[str, EntryPoint]]:
    return [("aican-transport-pipewire", EntryPoint(name=name, value=value, group=LAUNCHES))]


def test_the_rules_find_the_registered_adapters() -> None:
    assert "loopback" in {entry.name for entry in _entries()}


def test_an_adapter_name_is_registered_once_in_its_group() -> None:
    assert _repeated() == []


def test_every_registered_adapter_runs_the_conformance_suite_of_its_port() -> None:
    assert _without_conformance() == []


def test_a_command_is_named_after_the_port_and_the_adapter_of_its_package_and_lives_in_its_commands() -> None:
    assert _misplaced_commands(_registered(), _command_prefixes()) == []


def test_the_rules_name_the_commands_of_an_adapter_after_its_port_and_its_adapter() -> None:
    assert _command_prefixes()["aican-audio-source-file"] == "audio_source.file."


def test_the_rules_accept_a_command_named_after_its_adapter_in_its_commands() -> None:
    command = _command("audio_source.file.check", "aican_audio_source_file.commands.check:check")
    assert _misplaced_commands(command, _command_prefixes()) == []


def test_the_rules_refuse_a_command_named_after_another_adapter() -> None:
    command = _command("audio_source.folder.check", "aican_audio_source_file.commands.check:check")
    assert _misplaced_commands(command, _command_prefixes()) != []


def test_the_rules_refuse_a_command_outside_the_commands_of_its_package() -> None:
    command = _command("audio_source.file.check", "aican_audio_source_file.adapter:check")
    assert _misplaced_commands(command, _command_prefixes()) != []


def test_a_launch_is_named_after_the_port_and_the_adapter_of_its_package_and_lives_in_its_adapter() -> None:
    assert _misplaced_launches(_registered(), _command_prefixes()) == []


def test_the_rules_accept_a_launch_named_after_its_adapter_in_its_adapter() -> None:
    launch = _launch("transport.pipewire", "aican_transport_pipewire.adapter:LAUNCH")
    assert _misplaced_launches(launch, _command_prefixes()) == []


def test_the_rules_refuse_a_launch_named_after_another_adapter() -> None:
    launch = _launch("transport.mumble", "aican_transport_pipewire.adapter:LAUNCH")
    assert _misplaced_launches(launch, _command_prefixes()) != []


def test_the_rules_refuse_a_launch_outside_the_adapter_of_its_package() -> None:
    launch = _launch("transport.pipewire", "aican_transport_pipewire.device:LAUNCH")
    assert _misplaced_launches(launch, _command_prefixes()) != []
