import sys
from typing import Final

import grimp
import pytest

KERNEL: Final = "aican_kernel"
CONTRACTS: Final = (KERNEL, "aican_transport")
ALLOWED: Final = frozenset({"anyio", *CONTRACTS})


@pytest.fixture(scope="module")
def graph() -> grimp.ImportGraph:
    return grimp.build_graph(*CONTRACTS, include_external_packages=True, cache_dir=None)


def _outside(graph: grimp.ImportGraph, contract: str) -> list[str]:
    imported = {
        imported.split(".")[0]
        for module in graph.find_descendants(contract)
        for imported in graph.find_modules_directly_imported_by(module)
    }
    return sorted(top for top in imported if top not in sys.stdlib_module_names and top not in ALLOWED)


def _contracts_imported_by_the_kernel(graph: grimp.ImportGraph) -> list[str]:
    return sorted(
        imported
        for module in graph.find_descendants(KERNEL)
        for imported in graph.find_modules_directly_imported_by(module)
        if imported.split(".")[0] in CONTRACTS and imported.split(".")[0] != KERNEL
    )


@pytest.mark.parametrize("contract", CONTRACTS)
def test_a_contract_imports_only_the_standard_library_anyio_and_the_contracts(
    graph: grimp.ImportGraph, contract: str
) -> None:
    assert _outside(graph, contract) == []


def test_the_kernel_imports_no_port_contract(graph: grimp.ImportGraph) -> None:
    assert _contracts_imported_by_the_kernel(graph) == []


def test_the_rule_sees_what_a_contract_imports(graph: grimp.ImportGraph) -> None:
    assert "anyio" in {
        imported.split(".")[0] for imported in graph.find_modules_directly_imported_by("aican_kernel.bus")
    }
