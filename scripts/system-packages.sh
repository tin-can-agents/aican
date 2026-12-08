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


def needed(folder, seen):
    if folder in seen:
        return set()
    seen.add(folder)
    path = folder / "pyproject.toml"
    if not path.is_file():
        sys.exit(f"no member in {folder}")
    with path.open("rb") as file:
        tool = tomllib.load(file).get("tool", {})
    own = set(tool.get("aican", {}).get("tests", {}).get("system-packages", []))
    sources = tool.get("uv", {}).get("sources", {})
    linked = [Path("packages", name) for name, source in sorted(sources.items()) if source.get("workspace")]
    return own.union(*(needed(member, seen) for member in linked))


print(" ".join(sorted(set().union(*(needed(Path(folder), set()) for folder in sys.argv[1:])))))
' "$@")"
read -ra packages <<< "$listed"
if [ "$install" = false ]; then
  echo "${packages[*]}"
  exit 0
fi
if [ "${#packages[@]}" -eq 0 ]; then
  echo "no system package needed"
  exit 0
fi
sudo apt-get install --yes --no-install-recommends "${packages[@]}"
if [[ " ${packages[*]} " == *" pipewire-jack "* ]]; then
  sudo cp /usr/share/doc/pipewire/examples/ld.so.conf.d/pipewire-jack-*.conf /etc/ld.so.conf.d/
  sudo ldconfig
fi
