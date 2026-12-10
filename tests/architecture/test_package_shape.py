import ast
import sys
import tomllib
from pathlib import Path
from typing import Final, cast

import grimp
import pytest
import yaml

from tests.architecture.test_allowed_imports import DOMAIN_STANDARD_LIBRARY, LANGUAGE_EXTENSIONS, PURE_AUDIO
from tests.architecture.test_workspace import (
    KERNEL,
    SHARED,
    Member,
    adapter_members,
    all_members,
    allowed_imports,
    architecture,
)
from tests.integration.test_adapter_loading import ENGINES

ROOT: Final = Path(__file__).parents[2]
ADAPTERS: Final = adapter_members()
MEMBERS: Final = all_members()
UNMIGRATED: Final = frozenset(
    {
        "aican-acknowledgement-claude-code",
        "aican-acknowledgement-router",
        "aican-assistant-acp",
        "aican-assistant-claude-code",
        "aican-audio-source-file",
        "aican-audio-source-folder",
        "aican-audio-source-none",
        "aican-audio-source-stream",
        "aican-audio-source-subsonic",
        "aican-echo-filter-rapidfuzz",
        "aican-encoder-onnx",
        "aican-error-reporter-sentry",
        "aican-grammar-hassil",
        "aican-input-processor-livekit",
        "aican-input-processor-none",
        "aican-local-control-dbus",
        "aican-local-control-none",
        "aican-recording-files",
        "aican-recording-none",
        "aican-telemetry-sink-opentelemetry",
        "aican-tool-call-dbus",
        "aican-tool-sound-none",
        "aican-tool-sound-pipewire",
        "aican-tool-watch-dbus",
        "aican-transcriber-faster-whisper",
        "aican-transport-mumble",
        "aican-transport-pipewire",
        "aican-turn-detector-silence",
        "aican-turn-detector-smart-turn",
        "aican-voice-detector-silero",
    }
)
IMPORT_EXCEPTIONS: Final = frozenset(
    (importer, imported) for importer, imported in cast("list[list[str]]", architecture("imports")["exceptions"])
)
FILES_OF_THE_SHAPE: Final = frozenset({"__init__.py", "adapter.py", "settings.py", "py.typed"})
REQUIRED: Final = ("adapter.py", "settings.py")
COMMON_CONFORMANCE: Final = "AdapterConformance"
TEST_TOOLS: Final = allowed_imports("tests")
SETTINGS_PACKAGES: Final = allowed_imports("settings")
GLOB: Final = frozenset("*?[{")
WORKSPACE: Final = frozenset(member.module for member in MEMBERS)

type Table = dict[str, object]


def _document(path: Path) -> Table:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _import_contracts() -> list[Table]:
    linter = cast("Table", cast("Table", _document(ROOT / "pyproject.toml")["tool"])["importlinter"])
    return cast("list[Table]", linter["contracts"])


def _containers() -> frozenset[str]:
    return frozenset(
        container
        for contract in _import_contracts()
        if contract["type"] == "layers"
        for container in cast("list[str]", contract.get("containers", []))
    )


def _independent() -> frozenset[str]:
    return frozenset(
        module
        for contract in _import_contracts()
        if contract["type"] == "independence"
        for module in cast("list[str]", contract["modules"])
    )


def _module_folder(member: Member) -> Path:
    return member.folder / "src" / member.module


def _shapeless(member: Member) -> list[str]:
    folder = _module_folder(member)
    missing = [f"{member.name} has no {name}" for name in REQUIRED if not (folder / name).is_file()]
    beside = [
        f"{member.name} holds {path.name} beside adapter.py and settings.py"
        for path in sorted(folder.iterdir())
        if path.is_file() and path.name not in FILES_OF_THE_SHAPE
    ]
    return missing + beside


def _bases(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [ast.unparse(base) for node in ast.walk(tree) if isinstance(node, ast.ClassDef) for base in node.bases]


def _without_common_conformance(member: Member) -> list[str]:
    tests = sorted((member.folder / "tests").rglob("test_*.py"))
    runs = any(COMMON_CONFORMANCE in _bases(path) for path in tests)
    return [] if runs else [f"{member.name} does not run {COMMON_CONFORMANCE}"]


def _out_of_the_contracts(member: Member) -> list[str]:
    layered = [] if member.module in _containers() else [f"{member.name} is not a container of the layers contract"]
    techniques = _module_folder(member) / "implementation"
    independent = f"{member.module}.implementation.*"
    unlisted = not techniques.is_dir() or independent in _independent()
    return layered + ([] if unlisted else [f"{independent} is not in the independence contract"])


def _escapes(member: Member) -> list[str]:
    return _shapeless(member) + _without_common_conformance(member) + _out_of_the_contracts(member)


def _name(member: Member) -> str:
    return member.name


def _migrated() -> list[tuple[Member, Member]]:
    return [(adapter, contract) for adapter, contract in ADAPTERS if adapter.name not in UNMIGRATED]


def _within(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


def _top(module: str) -> str:
    return module.split(".", maxsplit=1)[0]


def _unit(module: str, package: str) -> str | None:
    parts = module.removeprefix(f"{package}.").split(".")
    if module == package:
        return None
    match parts:
        case ["domain", *_]:
            return "domain"
        case ["settings"]:
            return "settings"
        case ["implementation", technique, *_]:
            return f"implementation.{technique}"
        case ["adapter"] | ["commands", *_]:
            return "entry"
        case _:
            return None


def _domain_may_import(imported: str, package: str, contract: str) -> bool:
    return (
        _top(imported) in DOMAIN_STANDARD_LIBRARY | LANGUAGE_EXTENSIONS
        or _within(imported, f"{package}.domain")
        or (_within(imported, contract) and not _within(imported, f"{contract}.discovery"))
        or any(_within(imported, library) for library in PURE_AUDIO)
    )


def _settings_may_import(imported: str, package: str, contract: str) -> bool:
    return (
        _top(imported) in sys.stdlib_module_names
        or _top(imported) in SETTINGS_PACKAGES
        or _within(imported, f"{contract}.settings")
        or _within(imported, f"{package}.domain")
    )


def _technique_may_import(imported: str, package: str, contract: str, technique: str) -> bool:
    shared = (KERNEL, *SHARED)
    return (
        _top(imported) in sys.stdlib_module_names
        or _top(imported) not in WORKSPACE
        or _within(imported, f"{package}.{technique}")
        or _within(imported, f"{package}.domain")
        or _within(imported, contract)
        or any(_top(imported) == name.replace("-", "_") for name in shared)
    )


def _may_import(unit: str | None, imported: str, package: str, contract: str) -> bool:
    match unit:
        case "domain":
            return _domain_may_import(imported, package, contract)
        case "settings":
            return _settings_may_import(imported, package, contract)
        case str() as technique if technique.startswith("implementation."):
            return _technique_may_import(imported, package, contract, technique)
        case _:
            return True


@pytest.fixture(scope="module")
def graph() -> grimp.ImportGraph:
    return grimp.build_graph(*sorted(WORKSPACE - {"aican"}), include_external_packages=True, cache_dir=None)


def _imports_outside_their_base(graph: grimp.ImportGraph, adapter: Member, contract: Member) -> list[tuple[str, str]]:
    return [
        (importer, imported)
        for importer in sorted(graph.find_descendants(adapter.module))
        for imported in sorted(graph.find_modules_directly_imported_by(importer))
        if not _may_import(_unit(importer, adapter.module), imported, adapter.module, contract.module)
    ]


def _all_imports_outside_their_base(graph: grimp.ImportGraph) -> list[tuple[str, str]]:
    return [pair for adapter, contract in _migrated() for pair in _imports_outside_their_base(graph, adapter, contract)]


def _in_an_engine_module(importer: str, package: str) -> bool:
    return (_unit(importer, package) or "").startswith("implementation.") and importer.endswith(".engine")


def _engines_outside_an_engine_module(graph: grimp.ImportGraph, adapter: Member) -> list[str]:
    return [
        f"{importer} -> {imported}"
        for importer in sorted(graph.find_descendants(adapter.module))
        for imported in sorted(graph.find_modules_directly_imported_by(importer))
        if _top(imported) in ENGINES and not _in_an_engine_module(importer, adapter.module)
    ]


def _imported_by(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        *(alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names),
        *(node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module),
    ]


def _unit_of_a_test(path: Path, tests: Path) -> str | None:
    match path.relative_to(tests).parts:
        case ("domain", _):
            return "domain"
        case ("implementation", technique, _):
            return f"implementation.{technique}"
        case ("test_settings.py",):
            return "settings"
        case _:
            return None


def _test_imports_outside_their_unit(adapter: Member, contract: Member) -> list[str]:
    tests = adapter.folder / "tests"
    return [
        f"{path.relative_to(ROOT)} -> {imported}"
        for path in sorted(tests.rglob("test_*.py"))
        for imported in _imported_by(path)
        if _top(imported) not in TEST_TOOLS
        and not _may_import(_unit_of_a_test(path, tests), imported, adapter.module, contract.module)
        and not _within(imported, f"{adapter.module}.{_unit_of_a_test(path, tests)}")
    ]


def _mutation(member: Member) -> object:
    tool = cast("Table", member.document.get("tool", {}))
    return tool.get("mutmut")


def _expected_mutation(member: Member) -> object:
    if not (_module_folder(member) / "domain").is_dir():
        return None
    return {
        "source_paths": [f"src/{member.module}"],
        "only_mutate": [f"src/{member.module}/domain/*"],
        "pytest_add_cli_args": ["--no-cov"],
        "pytest_add_cli_args_test_selection": ["tests"],
    }


def _mutation_out_of_step() -> list[str]:
    return [
        member.name for member in MEMBERS if member.name != "aican" and _mutation(member) != _expected_mutation(member)
    ]


def _globs(rule: Table) -> list[str]:
    return [
        cast("str", glob)
        for key in ("paths", "select")
        for glob in cast("list[object]", rule.get(key) if isinstance(rule.get(key), list) else [])
    ]


def _layout_exceptions() -> list[str]:
    configuration = cast("Table", yaml.safe_load((ROOT / ".alint.yml").read_text(encoding="utf-8")))
    return sorted(
        glob.removeprefix("!")
        for rule in cast("list[Table]", configuration["rules"])
        for glob in _globs(rule)
        if glob.startswith("!packages/") and not GLOB & set(glob)
    )


def test_the_rules_find_the_adapters_and_their_contracts() -> None:
    assert ("aican-speech-openai", "aican-speech") in {(adapter.name, contract.name) for adapter, contract in ADAPTERS}


def test_an_adapter_not_yet_migrated_is_named_by_its_package() -> None:
    assert {adapter.name for adapter, _ in ADAPTERS} >= UNMIGRATED


@pytest.mark.parametrize("adapter", [adapter for adapter, _ in _migrated()], ids=_name)
def test_an_adapter_has_the_shape_of_a_package_runs_the_common_conformance_and_is_in_the_contracts(
    adapter: Member,
) -> None:
    assert _escapes(adapter) == []


@pytest.mark.parametrize("adapter", [adapter for adapter, _ in ADAPTERS if adapter.name in UNMIGRATED], ids=_name)
def test_an_adapter_named_as_not_yet_migrated_still_escapes_the_shape(adapter: Member) -> None:
    assert _escapes(adapter) != []


def test_the_rules_see_an_adapter_that_escapes_the_shape() -> None:
    assert _escapes(next(adapter for adapter, _ in ADAPTERS if adapter.name == "aican-transport-mumble"))


def test_the_layers_contract_holds_only_members_of_the_workspace() -> None:
    assert _containers() <= WORKSPACE


def test_each_layer_of_a_package_imports_only_its_base_or_a_named_exception(graph: grimp.ImportGraph) -> None:
    outside = sorted(set(_all_imports_outside_their_base(graph)) - IMPORT_EXCEPTIONS)
    assert outside == []


def test_every_named_exception_to_the_bases_is_still_needed(graph: grimp.ImportGraph) -> None:
    assert sorted(IMPORT_EXCEPTIONS - set(_all_imports_outside_their_base(graph))) == []


def test_the_bases_refuse_a_domain_that_reads_the_settings() -> None:
    assert not _may_import("domain", "aican_speech_openai.settings", "aican_speech_openai", "aican_speech")


def test_the_bases_refuse_a_technique_that_imports_another() -> None:
    assert not _may_import(
        "implementation.http", "aican_speech_openai.implementation.disk.cache", "aican_speech_openai", "aican_speech"
    )


def test_the_bases_let_a_technique_import_its_own_tool() -> None:
    assert _may_import("implementation.http", "httpx", "aican_speech_openai", "aican_speech")


@pytest.mark.parametrize("adapter", [adapter for adapter, _ in _migrated()], ids=_name)
def test_a_heavy_engine_is_imported_only_by_the_engine_module_of_a_technique(
    graph: grimp.ImportGraph, adapter: Member
) -> None:
    assert _engines_outside_an_engine_module(graph, adapter) == []


@pytest.mark.parametrize(("adapter", "contract"), _migrated(), ids=[adapter.name for adapter, _ in _migrated()])
def test_a_test_imports_only_what_its_unit_may_import_and_the_test_tools(adapter: Member, contract: Member) -> None:
    assert _test_imports_outside_their_unit(adapter, contract) == []


def test_every_package_with_a_domain_has_it_mutated_alone() -> None:
    assert _mutation_out_of_step() == []


def test_every_exception_of_the_layout_names_a_path_that_still_exists() -> None:
    assert [path for path in _layout_exceptions() if not (ROOT / path).exists()] == []
