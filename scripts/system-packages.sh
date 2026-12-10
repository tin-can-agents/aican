#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
install=false
if [ "${1:-}" = --install ]; then
  install=true
  shift
fi
if [ "$#" -eq 0 ]; then
  echo "usage: $0 [--install] <member folder>..." >&2
  exit 2
fi
listed="$(uv run --no-project --quiet python -I -c '
import sys
import tomllib
from pathlib import Path


def members(folder, seen):
    if folder in seen:
        return []
    seen.add(folder)
    path = folder / "pyproject.toml"
    if not path.is_file():
        sys.exit(f"no member in {folder}")
    with path.open("rb") as file:
        tool = tomllib.load(file).get("tool", {})
    sources = tool.get("uv", {}).get("sources", {})
    linked = [Path("packages", name) for name, source in sorted(sources.items()) if source.get("workspace")]
    return [tool.get("aican", {}).get("tests", {}), *(table for member in linked for table in members(member, seen))]


seen = set()
tables = [table for folder in sys.argv[1:] for table in members(Path(folder), seen)]
print(" ".join(sorted({package for table in tables for package in table.get("system-packages", [])})))
print("\n".join(dict.fromkeys(command for table in tables for command in table.get("prepare", []))))
' "$@")"
read -ra packages <<< "$(head -n 1 <<< "$listed")"
mapfile -t commands < <(tail -n +2 <<< "$listed" | sed '/^$/d')
if [ "$install" = false ]; then
  echo "${packages[*]}"
  exit 0
fi
missing=()
for package in "${packages[@]}"; do
  if [ "$(dpkg-query --show --showformat='${db:Status-Status}' "$package" 2>/dev/null)" != installed ]; then
    missing+=("$package")
  fi
done
if [ "${#missing[@]}" -eq 0 ]; then
  echo "no system package to install"
else
  sudo apt-get update
  sudo apt-get install --yes --no-install-recommends "${missing[@]}"
fi
for command in "${commands[@]}"; do
  bash -euo pipefail -c "$command"
done
