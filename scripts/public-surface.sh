#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project"
packages=()
for folder in packages/*/; do
  packages+=("$(basename "$folder")")
done
is_adapter() {
  local other
  for other in "${packages[@]}"; do
    if [ "$other" != aican-kernel ] && [ "$other" != aican-testing ] && [[ $1 == "$other"-* ]]; then
      return 0
    fi
  done
  return 1
}
for package in "${packages[@]}"; do
  if is_adapter "$package"; then
    continue
  fi
  tag="$(git tag --list "$package-v*" --sort=-v:refname | head -n 1)"
  if [ -z "$tag" ]; then
    echo "$package: no release tag yet, nothing to compare"
    continue
  fi
  uv run --frozen --quiet griffe check "${package//-/_}" --search "packages/$package/src" --against "$tag"
done
