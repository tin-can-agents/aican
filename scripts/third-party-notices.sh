#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
output="$(realpath "${1:-$project/LICENSE-THIRD-PARTY.txt}")"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mapfile -t unchecked < <("$project/scripts/unchecked-extras.sh")
UV_PROJECT_ENVIRONMENT="$work/environment" uv sync --project "$project" --locked --quiet --all-packages --exact --no-dev --all-extras "${unchecked[@]}" --no-install-workspace
(cd "$work" && uv run --project "$project" --frozen --quiet pip-licenses --python "$work/environment/bin/python" \
  --from=mixed --format=plain-vertical --with-license-file --no-license-path --with-notice-file > "$work/packages.txt")
cat "$work/packages.txt" "$project/THIRD-PARTY-MODELS.txt" > "$output"
