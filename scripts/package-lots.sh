#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "$#" -ne 1 ] || ! [[ $1 =~ ^[1-9][0-9]*$ ]]; then
  echo "usage: $0 <number of lots>" >&2
  exit 2
fi
uv workspace list --paths | jq --raw-input --slurp --compact-output --arg root "$PWD" --argjson count "$1" '
  split("\n")
  | map(select(. != "" and . != $root) | ltrimstr($root + "/"))
  | sort
  | to_entries
  | group_by(.key % $count)
  | to_entries
  | [{name: "workspace", folders: "workspace"}]
    + map({name: "\(.key + 1) of \($count)", folders: (.value | map(.value) | join(" "))})
'
