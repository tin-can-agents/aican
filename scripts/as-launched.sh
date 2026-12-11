#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
exec uv run --project "$project" --no-sync --quiet python -c '
import os
import sys
from importlib.metadata import entry_points

for launch in entry_points(group="aican.launches"):
    os.environ.update(launch.load().variables(os.environ))
os.execvp(sys.argv[1], sys.argv[1:])
' "$@"
