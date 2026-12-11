import ast
import tomllib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final, cast

import grimp
import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version

type Table = dict[str, object]

ROOT: Final = Path(__file__).parents[2]
PACKAGES: Final = ROOT / "packages"


def _document(path: Path) -> Table:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def architecture(section: str) -> Table:
    tool = cast("Table", _document(ROOT / "pyproject.toml")["tool"])
    return cast("Table", cast("Table", cast("Table", tool["aican"])["architecture"])[section])


def allowed_imports(kind: str) -> frozenset[str]:
    return frozenset(cast("list[str]", architecture("imports")[kind]))


NAMED: Final = architecture("members")
CORE: Final = cast("str", NAMED["core"])
KERNEL: Final = cast("str", NAMED["kernel"])
TESTING: Final = cast("str", NAMED["testing"])
SHARED: Final = frozenset(cast("list[str]", NAMED["shared"]))
DEPENDENCIES: Final = {
    role: frozenset(kinds) for role, kinds in cast("dict[str, list[str]]", architecture("dependencies")).items()
}
LICENCE: Final = "MIT"
LICENCE_FILES: Final = ["LICENSE"]
LICENCE_FILES_OF_THE_CORE: Final = ["LICENSE*"]
GROUP_PREFIX: Final = "aican."
COMMANDS: Final = "aican.commands"
LAUNCHES: Final = "aican.launches"
DISPATCHER: Final = ("aican", "aican")
INTERNAL_EXECUTABLES: Final = frozenset(
    {
        ("aican", "aican-bridge"),
        ("aican", "aican-serve-tool"),
        ("aican-tool-description-openapi", "aican-serve-openapi"),
    }
)


class Role(Enum):
    CORE = "core"
    KERNEL = "kernel"
    CONTRACT = "contract"
    ADAPTER = "adapter"
    TESTING = "testing"
    SHARED = "shared"


@dataclass(frozen=True, slots=True, kw_only=True)
class Member:
    name: str
    folder: Path
    document: Table

    @property
    def module(self) -> str:
        return self.name.replace("-", "_")

    @property
    def project(self) -> Table:
        return cast("Table", self.document["project"])

    @property
    def requirements(self) -> tuple[Requirement, ...]:
        return tuple(Requirement(text) for text in cast("list[str]", self.project.get("dependencies", [])))

    @property
    def groups(self) -> frozenset[str]:
        return frozenset(cast("dict[str, object]", self.project.get("entry-points", {})))

    @property
    def scripts(self) -> frozenset[str]:
        return frozenset(cast("dict[str, object]", self.project.get("scripts", {})))

    @property
    def sources(self) -> Table:
        uv = cast("Table", cast("Table", self.document.get("tool", {})).get("uv", {}))
        return cast("Table", uv.get("sources", {}))


def _member(folder: Path) -> Member:
    document = _document(folder / "pyproject.toml")
    return Member(name=cast("str", cast("Table", document["project"])["name"]), folder=folder, document=document)


def _members() -> dict[str, Member]:
    found = [_member(ROOT), *(_member(folder) for folder in sorted(PACKAGES.iterdir()))]
    return {member.name: member for member in found}


@pytest.fixture(scope="module")
def members() -> dict[str, Member]:
    return _members()


def _role(name: str, names: frozenset[str]) -> Role:
    fixed = {CORE: Role.CORE, KERNEL: Role.KERNEL, TESTING: Role.TESTING} | dict.fromkeys(SHARED, Role.SHARED)
    if name in fixed:
        return fixed[name]
    if any(name.startswith(f"{contract}-") for contract in names - fixed.keys()):
        return Role.ADAPTER
    return Role.CONTRACT


def _roles(members: dict[str, Member]) -> dict[str, Role]:
    names = frozenset(members)
    return {name: _role(name, names) for name in names}


def contract_members() -> tuple[Member, ...]:
    members = _members()
    return tuple(members[name] for name in sorted(_contracts(_roles(members))))


def adapter_members() -> tuple[tuple[Member, Member], ...]:
    members = _members()
    roles = _roles(members)
    return tuple(
        (members[name], members[_contract_of(name, roles)]) for name in sorted(members) if roles[name] is Role.ADAPTER
    )


def all_members() -> tuple[Member, ...]:
    return tuple(_members().values())


def _contract_of(adapter: str, roles: dict[str, Role]) -> str:
    return max(
        (name for name, role in roles.items() if role is Role.CONTRACT and adapter.startswith(f"{name}-")), key=len
    )


def _contracts(roles: dict[str, Role]) -> frozenset[str]:
    return frozenset(name for name, role in roles.items() if role is Role.CONTRACT)


def _its_contract(name: str, roles: dict[str, Role]) -> frozenset[str]:
    return frozenset({_contract_of(name, roles)}) if roles[name] is Role.ADAPTER else frozenset()


def _kinds(name: str, roles: dict[str, Role]) -> dict[str, frozenset[str]]:
    return {
        "kernel": frozenset({KERNEL}),
        "shared": SHARED,
        "contracts": _contracts(roles),
        "its-contract": _its_contract(name, roles),
    }


def _allowed(name: str, roles: dict[str, Role]) -> frozenset[str]:
    kinds = _kinds(name, roles)
    return frozenset(member for kind in DEPENDENCIES[roles[name].value] for member in kinds[kind])


def _declared(member: Member, names: frozenset[str]) -> frozenset[str]:
    return frozenset(requirement.name for requirement in member.requirements if requirement.name in names)


def _refused(members: dict[str, Member]) -> dict[str, list[str]]:
    roles = _roles(members)
    names = frozenset(members)
    return {
        name: sorted(_declared(member, names) - _allowed(name, roles))
        for name, member in members.items()
        if _declared(member, names) - _allowed(name, roles)
    }


def _forbidden(members: dict[str, Member]) -> list[tuple[str, str]]:
    roles = _roles(members)
    return sorted(
        (member.module, members[other].module)
        for name, member in members.items()
        for other in members.keys() - _allowed(name, roles) - {name}
    )


def _chains(graph: grimp.ImportGraph, forbidden: list[tuple[str, str]]) -> list[tuple[str, ...]]:
    found = (
        graph.find_shortest_chain(importer=importer, imported=imported, as_packages=True)
        for importer, imported in forbidden
    )
    return [chain for chain in found if chain is not None]


def _tool(name: str) -> Table:
    return cast("Table", cast("Table", _document(ROOT / "pyproject.toml")["tool"])[name])


def _layer_containers() -> list[str]:
    return [
        container
        for contract in cast("list[Table]", _tool("importlinter")["contracts"])
        for container in cast("list[str]", contract.get("containers", []))
    ]


def _lists_of_members() -> dict[str, list[str]]:
    groups = cast("dict[str, list[str]]", _document(ROOT / "pyproject.toml")["dependency-groups"])
    return {
        "dependency-groups.dev": [each for each in groups["dev"] if each.startswith(f"{CORE}-")],
        "tool.uv.sources": list(cast("Table", _tool("uv")["sources"])),
        "tool.coverage.run.source": cast("list[str]", cast("Table", _tool("coverage")["run"])["source"]),
        "tool.importlinter.root_packages": cast("list[str]", _tool("importlinter")["root_packages"]),
        "the containers of the layers contract": _layer_containers(),
    }


def _lowest(specifier: SpecifierSet) -> Version | None:
    floors = [Version(each.version) for each in specifier if each.operator == ">="]
    return floors[0] if len(floors) == 1 else None


def _compatible(requirement: Requirement) -> bool:
    lowest = _lowest(requirement.specifier)
    expected = None if lowest is None else SpecifierSet(f">={lowest},<{lowest.major + 1}")
    return requirement.specifier == expected


def _bounds_out_of_step(members: dict[str, Member]) -> list[str]:
    names = frozenset(members)
    return sorted(
        f"{name} -> {requirement}"
        for name, member in members.items()
        for requirement in member.requirements
        if requirement.name in names and not _compatible(requirement)
    )


def _not_from_the_workspace(members: dict[str, Member]) -> list[str]:
    names = frozenset(members)
    return sorted(
        f"{name} -> {requirement.name}"
        for name, member in members.items()
        for requirement in member.requirements
        if requirement.name in names and member.sources.get(requirement.name) != {"workspace": True}
    )


def _floors(members: dict[str, Member]) -> dict[str, Version | None]:
    return {
        name: _lowest(SpecifierSet(cast("str", member.project["requires-python"]))) for name, member in members.items()
    }


def _without_their_licence(members: dict[str, Member]) -> list[str]:
    return sorted(
        name
        for name, member in members.items()
        if member.project.get("license") != LICENCE
        or member.project.get("license-files") != (LICENCE_FILES_OF_THE_CORE if name == CORE else LICENCE_FILES)
        or not (member.folder / "LICENSE").is_file()
    )


def _misplaced(members: dict[str, Member]) -> list[str]:
    return sorted(
        name
        for name, member in members.items()
        if name != CORE
        and (member.folder.name != name or not (member.folder / "src" / member.module / "__init__.py").is_file())
    )


def _unmeasured(members: dict[str, Member]) -> list[str]:
    measured = _lists_of_members()["tool.coverage.run.source"]
    return sorted(member.module for member in members.values() if member.module not in measured)


def _locked_members() -> list[str]:
    manifest = cast("Table", _document(ROOT / "uv.lock")["manifest"])
    return sorted(cast("list[str]", manifest["members"]))


def _locked_packages(lock: Path) -> frozenset[str]:
    return frozenset(cast("str", package["name"]) for package in cast("list[Table]", _document(lock)["package"]))


def _server_projects() -> list[Path]:
    return sorted(PACKAGES.glob("*/src/*/resources/pyproject.toml"))


def _group(contract: str) -> str:
    port = contract.removeprefix("aican-").replace("-", "_")
    return f"{GROUP_PREFIX}{port}{'es' if port.endswith('ch') else 's'}"


def _groups_allowed(name: str, members: dict[str, Member]) -> frozenset[str]:
    roles = _roles(members)
    match roles[name]:
        case Role.ADAPTER:
            return frozenset({_group(_contract_of(name, roles)), COMMANDS, LAUNCHES})
        case Role.TESTING:
            return frozenset(_group(contract) for contract in _declared(members[name], _contracts(roles)))
        case Role.CORE | Role.KERNEL | Role.CONTRACT | Role.SHARED:
            return frozenset()


def _registrations_out_of_step(members: dict[str, Member]) -> dict[str, list[str]]:
    roles = _roles(members)
    return {
        name: sorted(member.groups)
        for name, member in members.items()
        if not member.groups <= _groups_allowed(name, members)
        or (roles[name] is Role.ADAPTER and not member.groups - {COMMANDS, LAUNCHES})
    }


def _declared_scripts(members: dict[str, Member]) -> frozenset[tuple[str, str]]:
    return frozenset((name, script) for name, member in members.items() for script in member.scripts)


def _scripts_of_packages(members: dict[str, Member]) -> list[tuple[str, str]]:
    return sorted(_declared_scripts(members) - INTERNAL_EXECUTABLES - {DISPATCHER})


def _unused_internal_executables(members: dict[str, Member]) -> list[tuple[str, str]]:
    return sorted(INTERNAL_EXECUTABLES - _declared_scripts(members))


def test_the_rules_find_the_core_the_kernel_a_contract_and_the_testing_package(members: dict[str, Member]) -> None:
    assert set(_roles(members).values()) >= {Role.CORE, Role.KERNEL, Role.CONTRACT, Role.TESTING}


def test_the_rules_find_a_shared_package_and_do_not_take_it_for_a_contract(members: dict[str, Member]) -> None:
    assert {name for name, role in _roles(members).items() if role is Role.SHARED} == SHARED


def _roles_without_their_line() -> frozenset[str]:
    return frozenset(role.value for role in Role) ^ DEPENDENCIES.keys()


def _unknown_kinds(members: dict[str, Member]) -> frozenset[str]:
    known = _kinds(CORE, _roles(members)).keys()
    return frozenset(kind for kinds in DEPENDENCIES.values() for kind in kinds) - known


def test_the_table_of_dependencies_gives_every_role_its_line() -> None:
    assert _roles_without_their_line() == frozenset()


def test_the_table_of_dependencies_names_only_kinds_of_members_the_rules_know(members: dict[str, Member]) -> None:
    assert _unknown_kinds(members) == frozenset()


def test_the_rules_tell_an_adapter_from_its_contract() -> None:
    names = frozenset({CORE, KERNEL, TESTING, "aican-transport", "aican-transport-mumble"})
    assert _role("aican-transport-mumble", names) is Role.ADAPTER


def test_every_package_of_the_folder_is_a_member_of_the_workspace(members: dict[str, Member]) -> None:
    assert _locked_members() == sorted(members)


def test_coverage_measures_every_member_of_the_workspace(members: dict[str, Member]) -> None:
    assert _unmeasured(members) == []


def test_a_package_lives_in_a_folder_named_after_it_with_its_module_named_after_it(members: dict[str, Member]) -> None:
    assert _misplaced(members) == []


def test_a_package_depends_only_on_the_members_its_role_allows(members: dict[str, Member]) -> None:
    assert _refused(members) == {}


@pytest.fixture(scope="module")
def graph(members: dict[str, Member]) -> grimp.ImportGraph:
    return grimp.build_graph(*sorted(member.module for member in members.values()), cache_dir=None)


def test_a_package_reaches_no_member_its_role_does_not_allow_even_through_another_module(
    graph: grimp.ImportGraph, members: dict[str, Member]
) -> None:
    assert _chains(graph, _forbidden(members)) == []


def test_the_rules_refuse_a_package_the_members_its_role_does_not_allow(members: dict[str, Member]) -> None:
    assert {
        ("aican", "aican_transport_mumble"),
        ("aican_transport", "aican"),
        ("aican_transport_mumble", "aican_speech"),
        ("aican_kernel", "aican_transport"),
        ("aican_audio", "aican_kernel"),
        ("aican_testing", "aican_transport_mumble"),
    } <= set(_forbidden(members))


def test_the_rules_refuse_every_member_to_the_kernel(members: dict[str, Member]) -> None:
    refused = {imported for importer, imported in _forbidden(members) if importer == "aican_kernel"}
    assert refused == {member.module for name, member in members.items() if name != KERNEL}


def _graph_of(*imports: tuple[str, str]) -> grimp.ImportGraph:
    graph = grimp.ImportGraph()
    _ = [graph.add_module(module) for module in dict.fromkeys(module for pair in imports for module in pair)]
    _ = [graph.add_import(importer=importer, imported=imported) for importer, imported in imports]
    return graph


def test_the_rules_see_a_member_reached_through_another_module() -> None:
    graph = _graph_of(("a", "a.one"), ("a.one", "b.two"), ("b.two", "c.three"), ("b", "c"))
    assert _chains(graph, [("a", "c"), ("c", "a")]) == [("a.one", "b.two", "c.three")]


def test_import_linter_reads_every_member_of_the_workspace(members: dict[str, Member]) -> None:
    roots = cast("list[str]", _tool("importlinter")["root_packages"])
    assert sorted(roots) == sorted(member.module for member in members.values())


def test_the_lists_of_members_are_sorted_so_that_two_new_packages_seldom_meet() -> None:
    assert {name: sorted(listed) for name, listed in _lists_of_members().items()} == _lists_of_members()


def test_a_package_depends_on_another_member_within_a_compatible_range(members: dict[str, Member]) -> None:
    assert _bounds_out_of_step(members) == []


def test_a_package_takes_another_member_from_the_workspace(members: dict[str, Member]) -> None:
    assert _not_from_the_workspace(members) == []


def test_every_package_has_the_same_python_floor(members: dict[str, Member]) -> None:
    assert set(_floors(members).values()) == {Version("3.14")}


def test_every_package_declares_the_mit_licence_and_ships_its_text(members: dict[str, Member]) -> None:
    assert _without_their_licence(members) == []


def test_an_adapter_registers_its_entry_points_in_the_group_of_its_port_and_only_there(
    members: dict[str, Member],
) -> None:
    assert _registrations_out_of_step(members) == {}


def test_a_package_declares_no_executable_but_the_internal_ones_listed(members: dict[str, Member]) -> None:
    assert _scripts_of_packages(members) == []


def test_the_core_declares_the_aican_command(members: dict[str, Member]) -> None:
    assert DISPATCHER in _declared_scripts(members)


def test_every_internal_executable_listed_is_still_declared(members: dict[str, Member]) -> None:
    assert _unused_internal_executables(members) == []


def test_the_server_of_an_adapter_is_locked_apart_from_the_workspace() -> None:
    projects = _server_projects()
    names = {_member(project.parent).name for project in projects}

    assert projects
    assert names.isdisjoint(_locked_packages(ROOT / "uv.lock"))
    assert all(project.with_name("uv.lock").is_file() for project in projects)


def test_the_workspace_installs_no_speech_server() -> None:
    assert "vllm" not in _locked_packages(ROOT / "uv.lock")
    assert "vllm" in _locked_packages(
        PACKAGES / "aican-speech-openai" / "src" / "aican_speech_openai" / "resources" / "uv.lock"
    )


def _imported(path: Path) -> frozenset[str]:
    nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))))
    plain = (alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names)
    named = (node.module for node in nodes if isinstance(node, ast.ImportFrom) and node.module is not None)
    return frozenset(module.split(".", maxsplit=1)[0] for module in (*plain, *named))


def _tests_of_the_core() -> list[Path]:
    return sorted((ROOT / "tests").rglob("*.py"))


def _adapters_imported_by_the_core_tests() -> list[str]:
    adapters = frozenset(adapter.module for adapter, _ in adapter_members())
    return [
        f"{path.relative_to(ROOT)}: {module}"
        for path in _tests_of_the_core()
        for module in sorted(_imported(path) & adapters)
    ]


def test_the_rules_find_what_the_tests_of_the_core_import() -> None:
    assert "aican_testing" in frozenset(module for path in _tests_of_the_core() for module in _imported(path))


def test_no_test_of_the_core_imports_an_adapter() -> None:
    assert _adapters_imported_by_the_core_tests() == []
