import ast
from collections import Counter
from importlib.metadata import Distribution, EntryPoint, distributions
from pathlib import Path
from typing import Final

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
        if not _runs_its_conformance(distribution, entry)
    ]


def test_the_rules_find_the_registered_adapters() -> None:
    assert "loopback" in {entry.name for entry in _entries()}


def test_an_adapter_name_is_registered_once_in_its_group() -> None:
    assert _repeated() == []


def test_every_registered_adapter_runs_the_conformance_suite_of_its_port() -> None:
    assert _without_conformance() == []
