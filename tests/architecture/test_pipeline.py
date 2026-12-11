import ast
import sys
from pathlib import Path
from typing import Final

import pytest

ROOT: Final = Path(__file__).parents[2]
ASSEMBLY: Final = tuple(
    f"aican.entrypoints.{module}"
    for module in (
        "voice",
        "pipeline",
        "reloading",
        "running",
        "side_channels",
        "control.direct_orders",
        "control.local",
        "conversation.call",
        "conversation.mouth",
        "conversation.updates",
        "hearing.heard",
        "hearing.listening",
        "speaking.audio_out",
        "speaking.mixing",
        "speaking.text_stages",
        "speaking.voicing",
        "speaking.waking",
        "understanding.acknowledging",
        "understanding.routing",
        "understanding.text_stages",
    )
)


def _tree(module: str) -> ast.Module:
    return ast.parse(_source_of(module).read_text(encoding="utf-8"), filename=module)


def _imported_modules(module: str) -> list[str]:
    return [node.module or "" for node in ast.walk(_tree(module)) if isinstance(node, ast.ImportFrom)]


def _imported_names(module: str) -> frozenset[str]:
    return frozenset(
        alias.name for node in ast.walk(_tree(module)) if isinstance(node, ast.ImportFrom) for alias in node.names
    )


@pytest.mark.parametrize("assembly", ASSEMBLY)
def test_the_assembly_of_the_pipeline_finds_no_adapter_itself(assembly: str) -> None:
    assert [module for module in _imported_modules(assembly) if module.rsplit(".", 1)[-1] == "discovery"] == []


@pytest.mark.parametrize("assembly", ASSEMBLY)
def test_the_assembly_of_the_pipeline_takes_every_adapter_from_the_factory_of_its_port(assembly: str) -> None:
    assert "adapter_of" not in _imported_names(assembly)


def _source_of(module: str) -> Path:
    return ROOT / "src" / Path(*module.split(".")).with_suffix(".py")


def _packages_of(module: str) -> set[str]:
    tree = _tree(module)
    imported = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    imported += [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    return {name.split(".", 1)[0] for name in imported}


def _reaches_a_tool(module: str) -> bool:
    outside = _packages_of(module) - sys.stdlib_module_names - {"aican", "anyio"}
    return any(not name.startswith("aican_") for name in outside)


def _built_in_the_core(assembly: str) -> list[str]:
    return [
        module for module in _imported_modules(assembly) if module.startswith(("aican.features.", "aican.libraries."))
    ]


@pytest.mark.parametrize("assembly", ASSEMBLY)
def test_the_assembly_of_the_pipeline_builds_no_adapter_of_a_tool_itself(assembly: str) -> None:
    assert [module for module in _built_in_the_core(assembly) if _reaches_a_tool(module)] == []


def test_a_module_that_imports_the_library_of_a_tool_is_seen_to_reach_it() -> None:
    assert _reaches_a_tool("aican.entrypoints.command_line")
