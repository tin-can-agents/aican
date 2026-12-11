#!/usr/bin/env bash
set -euo pipefail
project="$(cd "$(dirname "$0")/.." && pwd)"
cd "$project"
if [ "$#" -eq 0 ]; then
  mapfile -t members < <(uv workspace list --paths | grep --invert-match --line-regexp --fixed-strings "$project" | sort)
  set -- workspace "${members[@]#"$project/"}"
fi
if [ "$#" -gt 1 ]; then
  failed=()
  for folder in "$@"; do
    "$project/scripts/$(basename "$0")" "$folder" || failed+=("${folder%/}")
  done
  if [ "${#failed[@]}" -gt 0 ]; then
    echo "${#failed[@]} of $# failed: ${failed[*]}" >&2
    exit 1
  fi
  echo "all $# passed"
  exit 0
fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
environment="$work/environment"
if [ -n "${RESOLUTION:-}" ]; then
  sync=(uv sync --resolution "$RESOLUTION")
else
  sync=(uv sync --locked)
fi
uv export --frozen --only-group dev --no-emit-workspace --no-hashes --no-header --no-annotate > "$work/development.txt"
grep -E '^(deptry|hypothesis|pytest|pytest-cov|pytest-timeout)==' "$work/development.txt" > "$work/tools.txt"
in_environment() {
  UV_PROJECT_ENVIRONMENT="$environment" "$@"
}
with_tools() {
  in_environment uv run --no-sync --frozen --quiet --with-requirements "$work/tools.txt" --with-editable "$project/packages/aican-testing" "$@"
}
licences() {
  uv run --frozen --quiet pip-licenses --python "$environment/bin/python" > /dev/null
}
exceptions_still_needed() {
  (cd "$work" && uv run --project "$project" --frozen --quiet pip-licenses --python "$environment/bin/python" \
    --from=mixed --format=json > "$work/licences.json")
  uv run --frozen --quiet python -I -c '
import json
import sys
import tomllib

with open("pyproject.toml", "rb") as file:
    configuration = tomllib.load(file)["tool"]["pip-licenses"]
with open(sys.argv[1], encoding="utf-8") as file:
    found = {f"{entry["Name"]}:{entry["Version"]}": entry["License"] for entry in json.load(file)}
allowed = set(configuration["allow-only"].split(";"))
needless = [exception for exception in configuration["ignore-packages"] if exception not in found or found[exception] in allowed]
if needless:
    sys.exit("Licence exceptions not installed at their version or no longer needed: " + ", ".join(needless))
' "$work/licences.json"
}
folder="${1%/}"
if [ "$folder" = workspace ]; then
  echo "workspace: every member with every extra but cuda, without the development tools"
  in_environment "${sync[@]}" --quiet --all-packages --exact --no-dev --all-extras --no-extra cuda
  licences
  exceptions_still_needed
  exit 0
fi
package="$(basename "$folder")"
echo "$package: its own dependencies only"
in_environment "${sync[@]}" --quiet --package "$package" --exact
if [ "${STAGE:-}" = integration ]; then
  with_tools pytest "$folder/tests" -m integration --no-cov --quiet -p no:cacheprovider
  exit 0
fi
with_tools deptry "$folder/src" --config "$folder/pyproject.toml"
with_tools pytest "$folder/tests" --no-cov --quiet -p no:cacheprovider
licences
