import ast
import sys
from pathlib import Path
from typing import Final

ROOT: Final = Path(__file__).parents[2]
ASSEMBLY: Final = ROOT / "src" / "aican" / "entrypoints" / "voice.py"


def _tree() -> ast.Module:
    return ast.parse(ASSEMBLY.read_text(encoding="utf-8"), filename=str(ASSEMBLY))


def _imported_modules() -> list[str]:
    return [node.module or "" for node in ast.walk(_tree()) if isinstance(node, ast.ImportFrom)]


def _imported_names() -> frozenset[str]:
    return frozenset(
        alias.name for node in ast.walk(_tree()) if isinstance(node, ast.ImportFrom) for alias in node.names
    )


def test_the_assembly_of_the_pipeline_finds_no_adapter_itself() -> None:
    assert [module for module in _imported_modules() if module.rsplit(".", 1)[-1] == "discovery"] == []


def test_the_assembly_of_the_pipeline_takes_every_adapter_from_the_factory_of_its_port() -> None:
    assert "adapter_of" not in _imported_names()


def _source_of(module: str) -> Path:
    return ROOT / "src" / Path(*module.split(".")).with_suffix(".py")


def _packages_of(module: str) -> set[str]:
    tree = ast.parse(_source_of(module).read_text(encoding="utf-8"))
    imported = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    imported += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    return {name.split(".", 1)[0] for name in imported}


def _reaches_a_tool(module: str) -> bool:
    outside = _packages_of(module) - sys.stdlib_module_names - {"aican", "anyio"}
    return any(not name.startswith("aican_") for name in outside)


def _built_in_the_core() -> list[str]:
    return [module for module in _imported_modules() if module.startswith(("aican.features.", "aican.libraries."))]


def test_the_assembly_of_the_pipeline_builds_no_adapter_of_a_tool_itself() -> None:
    assert [module for module in _built_in_the_core() if _reaches_a_tool(module)] == []


def test_a_module_that_imports_the_library_of_a_tool_is_seen_to_reach_it() -> None:
    assert _reaches_a_tool("aican.features.control.abilities.serve_tools.implementation.bus_names")
