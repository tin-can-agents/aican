import ast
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
