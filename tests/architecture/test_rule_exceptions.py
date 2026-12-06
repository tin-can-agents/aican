import json
import sys
from pathlib import Path
from typing import Final, cast

import anyio
import pytest
import yaml

ROOT: Final = Path(__file__).parents[2]
RULES: Final = ROOT / ".ast-grep" / "rules"
PATTERN: Final = frozenset("*?[{")

type Rule = dict[str, object]


def _rule(path: Path) -> Rule:
    return cast("Rule", yaml.safe_load(path.read_text(encoding="utf-8")))


def _rules() -> list[Rule]:
    return [_rule(path) for path in sorted(RULES.glob("*.yml"))]


def _exceptions(rule: Rule) -> list[str]:
    return [path for path in cast("list[str]", rule.get("ignores", [])) if not PATTERN & set(path)]


def _exception_cases() -> list[tuple[Rule, str]]:
    return [(rule, path) for rule in _rules() for path in _exceptions(rule)]


def _without_its_exceptions(rule: Rule) -> str:
    return json.dumps({key: value for key, value in rule.items() if key not in {"files", "ignores"}})


async def _matches(rule: Rule, path: str) -> list[object]:
    scanned = await anyio.run_process(
        [
            str(Path(sys.executable).parent / "ast-grep"),
            "scan",
            "--inline-rules",
            _without_its_exceptions(rule),
            "--json=compact",
            path,
        ],
        cwd=ROOT,
        check=False,
    )
    return cast("list[object]", json.loads(scanned.stdout))


def test_the_rules_read_the_scope_and_exceptions_of_every_rule() -> None:
    assert {"core-chooses-no-adapter-by-its-name", "only-discovery-reads-package-metadata"} <= {
        cast("str", rule["id"]) for rule in _rules()
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("rule", "path"), _exception_cases(), ids=[f"{rule['id']}:{path}" for rule, path in _exception_cases()]
)
async def test_an_exception_to_a_rule_names_a_file_that_still_breaks_it(rule: Rule, path: str) -> None:
    assert await _matches(rule, path)


@pytest.mark.anyio
async def test_a_rule_without_its_scope_finds_what_its_scope_leaves_out() -> None:
    discovery = next(rule for rule in _rules() if rule["id"] == "only-discovery-reads-package-metadata")
    assert await _matches(discovery, "packages/aican-transport/src/aican_transport/discovery.py")
