#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for project in packages/*/src/*/resources/pyproject.toml; do
  uv lock --check --project "$(dirname "$project")"
done
