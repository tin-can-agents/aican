#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project"
folders=(.)
for domain in packages/*/src/*/domain; do
  folders+=("${domain%%/src/*}")
done
survived=0
for folder in "${folders[@]}"; do
  echo "== $folder"
  (cd "$folder" && uv run --frozen mutmut run > /dev/null)
  results="$(cd "$folder" && uv run --frozen mutmut results)"
  echo "$results"
  if grep -q ': survived' <<< "$results"; then
    survived=1
  fi
done
exit "$survived"
