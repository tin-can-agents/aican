import sys
import tomllib
from collections.abc import Callable, Iterable
from importlib.metadata import packages_distributions
from pathlib import Path
from typing import Final, cast

import grimp
import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from tests.architecture.test_workspace import Member, all_members

ROOT: Final = Path(__file__).parents[2]
MEMBERS: Final = all_members()
WORKSPACE: Final = frozenset(canonicalize_name(member.name) for member in MEMBERS)

type Table = dict[str, object]


def _linter() -> Table:
    document = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return cast("Table", cast("Table", document["tool"])["importlinter"])


ROOT_PACKAGES: Final = frozenset(cast("list[str]", _linter()["root_packages"]))


@pytest.fixture(scope="module")
def graph() -> grimp.ImportGraph:
    return grimp.build_graph(*sorted(ROOT_PACKAGES), include_external_packages=True, cache_dir=None)


def _protected_contracts() -> list[Table]:
    return [contract for contract in cast("list[Table]", _linter()["contracts"]) if contract["type"] == "protected"]


def _modules_of_distributions() -> dict[str, frozenset[str]]:
    pairs = [
        (canonicalize_name(distribution), module)
        for module, distributions in packages_distributions().items()
        for distribution in distributions
    ]
    return {name: frozenset(module for each, module in pairs if each == name) for name, _ in pairs}


def _runtime_requirements(member: Member) -> list[Requirement]:
    extras = cast("dict[str, list[str]]", member.project.get("optional-dependencies", {}))
    texts = [
        *cast("list[str]", member.project.get("dependencies", [])),
        *(text for each in extras.values() for text in each),
    ]
    return [
        requirement for requirement in map(Requirement, texts) if canonicalize_name(requirement.name) not in WORKSPACE
    ]


def _members_required_by(member: Member) -> list[Member]:
    by_name = {canonicalize_name(each.name): each for each in MEMBERS}
    names = {canonicalize_name(requirement.name) for requirement in member.requirements}
    return [by_name[name] for name in sorted(names & WORKSPACE)]


def _reach(member: Member) -> list[Member]:
    return [member, *(reached for required in _members_required_by(member) for reached in _reach(required))]


def _declarations(reach: Callable[[Member], list[Member]]) -> list[tuple[str, str]]:
    modules = _modules_of_distributions()
    return [
        (module, member.module)
        for member in MEMBERS
        for reached in reach(member)
        for requirement in _runtime_requirements(reached)
        for module in modules.get(canonicalize_name(requirement.name), frozenset())
    ]


def _by_module(declarations: list[tuple[str, str]]) -> dict[str, frozenset[str]]:
    return {module: frozenset(member for each, member in declarations if each == module) for module, _ in declarations}


def _declarers() -> dict[str, frozenset[str]]:
    return _by_module(_declarations(lambda member: [member]))


def _bringers() -> dict[str, frozenset[str]]:
    return _by_module(_declarations(_reach))


def _protected_modules() -> frozenset[str]:
    return frozenset(
        module for contract in _protected_contracts() for module in cast("list[str]", contract["protected_modules"])
    )


def _top(module: str) -> str:
    return module.split(".", maxsplit=1)[0]


def _unconfined(graph: grimp.ImportGraph) -> list[str]:
    return sorted(module for module in _declarers() if module in graph.modules and module not in _protected_modules())


def _outside_the_declarers(importers: Iterable[str], declarers: frozenset[str]) -> list[str]:
    return [importer for importer in importers if _top(importer) not in declarers]


def _allowed_beyond_their_declarers() -> list[str]:
    declarers = _bringers()
    return sorted(
        f"{module} <- {importer}"
        for contract in _protected_contracts()
        for module in cast("list[str]", contract["protected_modules"])
        if _top(module) not in ROOT_PACKAGES and module not in sys.stdlib_module_names
        for importer in _outside_the_declarers(
            cast("list[str]", contract["allowed_importers"]), declarers.get(module, frozenset())
        )
    )


def test_the_rules_find_the_modules_a_declared_dependency_brings() -> None:
    assert {"aican_transport_mumble", "aican"} <= _declarers()["anyio"]


def test_every_declared_dependency_a_module_imports_has_a_protected_contract(graph: grimp.ImportGraph) -> None:
    assert _unconfined(graph) == []


def test_a_protected_contract_lets_only_the_members_that_declare_a_dependency_import_it() -> None:
    assert _allowed_beyond_their_declarers() == []


def test_a_member_may_import_what_a_member_it_requires_declares() -> None:
    assert "aican_local_control" in _bringers()["anyio"]


def test_the_rules_see_an_importer_that_does_not_declare_the_dependency() -> None:
    assert _outside_the_declarers(["aican_kernel.bus"], frozenset({"aican"})) == ["aican_kernel.bus"]
