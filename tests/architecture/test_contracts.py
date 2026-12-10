import sys
import tomllib
from pathlib import Path
from typing import Final, cast

import grimp
import pytest
import yaml

from tests.architecture.test_workspace import KERNEL as KERNEL_PACKAGE
from tests.architecture.test_workspace import allowed_imports, contract_members

ROOT: Final = Path(__file__).parents[2]
KERNEL: Final = KERNEL_PACKAGE.replace("-", "_")
CONTRACTS: Final = tuple(member.module for member in contract_members())
PURE: Final = (KERNEL, *CONTRACTS)
CORE_DOMAINS: Final = "src/aican/features/**/domain/**"
PACKAGE_DOMAINS: Final = "packages/*/src/*/domain/**"
DISCOVERY: Final = "packages/*/src/*/discovery.py"
RULES: Final = tuple(
    path for path in sorted((ROOT / ".ast-grep" / "rules").glob("domain-*.yml")) if "-test-" not in path.name
)


@pytest.fixture(scope="module")
def graph() -> grimp.ImportGraph:
    return grimp.build_graph(*PURE, include_external_packages=True, cache_dir=None)


def _outside(graph: grimp.ImportGraph, contract: str) -> list[str]:
    allowed = {KERNEL, contract, *allowed_imports("contract")}
    imported = {
        imported.split(".")[0]
        for module in graph.find_descendants(contract)
        for imported in graph.find_modules_directly_imported_by(module)
    }
    return sorted(top for top in imported if top not in sys.stdlib_module_names and top not in allowed)


def _folders() -> list[str]:
    return [member.folder.relative_to(ROOT).as_posix() for member in contract_members()]


def _scope_of_the_contracts() -> str:
    names = ",".join(folder.removeprefix("packages/aican-") for folder in _folders())
    return f"packages/aican-{{{names}}}/src/**/*.py"


def _per_file_ignores() -> dict[str, list[str]]:
    document = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return cast("dict[str, list[str]]", document["tool"]["ruff"]["lint"]["per-file-ignores"])


@pytest.mark.parametrize("contract", PURE)
def test_a_contract_imports_only_the_standard_library_anyio_and_the_kernel(
    graph: grimp.ImportGraph, contract: str
) -> None:
    assert _outside(graph, contract) == []


def test_the_rule_sees_what_a_contract_imports(graph: grimp.ImportGraph) -> None:
    assert "anyio" in {
        imported.split(".")[0] for imported in graph.find_modules_directly_imported_by("aican_kernel.bus")
    }


def _without_discovery() -> list[str]:
    return [
        member.name
        for member in contract_members()
        if not (member.folder / "src" / member.module / "discovery.py").is_file()
    ]


def test_every_contract_holds_the_discovery_its_conformance_suite_is_paired_with() -> None:
    assert _without_discovery() == []


def test_the_rules_find_the_contracts_of_the_workspace() -> None:
    assert {"aican_transport", "aican_speech"} <= set(CONTRACTS)


def test_there_are_purity_rules_to_check() -> None:
    assert "domain-no-raise.yml" in {path.name for path in RULES}


@pytest.mark.parametrize("path", RULES, ids=[path.stem for path in RULES])
def test_a_purity_rule_covers_every_contract_but_its_discovery_and_every_domain_of_a_package(path: Path) -> None:
    rule = cast("dict[str, object]", yaml.safe_load(path.read_text(encoding="utf-8")))

    assert rule["files"] == [f"{CORE_DOMAINS}/*.py", _scope_of_the_contracts(), f"{PACKAGE_DOMAINS}/*.py"]
    assert rule["ignores"] == [DISCOVERY]


def test_ruff_bans_the_impure_calls_in_every_contract_but_its_discovery_and_every_domain_of_a_package() -> None:
    sources = ",".join([CORE_DOMAINS, PACKAGE_DOMAINS, *(f"{folder}/src/**" for folder in _folders())])
    ignores = _per_file_ignores()

    assert [pattern for pattern, codes in ignores.items() if "TID251" in codes] == [f"!{{{sources}}}", DISCOVERY]
