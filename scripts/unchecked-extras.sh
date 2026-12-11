#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
uv run --no-project --quiet python -I -c '
import tomllib
from pathlib import Path

for path in sorted(Path("packages").glob("*/pyproject.toml")):
    licences = tomllib.loads(path.read_text(encoding="utf-8")).get("tool", {}).get("aican", {}).get("licences", {})
    for extra in licences.get("unchecked-extras", []):
        print(f"--no-extra\n{extra}")
'
