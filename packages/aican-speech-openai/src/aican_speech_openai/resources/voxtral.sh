#!/usr/bin/env bash
set -euo pipefail
unit=aican-voxtral
owned="Voxtral, started by Aican"
host=127.0.0.1
port=8123
model=mistralai/Voxtral-4B-TTS-2603
project="$(cd "$(dirname "$0")" && pwd)"
export UV_PROJECT_ENVIRONMENT="${XDG_DATA_HOME:-$HOME/.local/share}/aican/voxtral"
ready_within=600
restart_after=5
starts_at_most=3
starts_within=3600
gpu_needed=10000
health_every=1
health_timeout=2
health="while kill -0 \$MAINPID 2>/dev/null; do curl --silent --fail --output /dev/null --max-time $health_timeout http://$host:$port/health && exit 0; sleep $health_every; done; exit 1"
active() { systemctl --user is-active "$unit" || true; }
property() { systemctl --user show --property="$1" --value "$unit"; }
gpu_free() { nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null | sort -n | tail -n 1; }
state="$(active)"
case "${1:-}" in
  install)
    uv sync --project "$project" --frozen
    uv run --project "$project" --frozen hf download "$model"
    ;;
  start)
    shift
    no_block=()
    description=()
    for option in "$@"; do
      case "$option" in
        --no-block) no_block=(--no-block) ;;
        --owned) description=(--description="$owned") ;;
        *) echo "unknown option: $option" >&2; exit 2 ;;
      esac
    done
    case "$state" in
      active) exit 0 ;;
      activating) exec systemctl --user start "${no_block[@]}" "$unit" ;;
      deactivating) systemctl --user stop "$unit" ;;
    esac
    if ! snapshot="$(HF_HUB_OFFLINE=1 uv run --project "$project" --frozen --offline hf download --quiet "$model")"; then
      echo "$model or its environment is not installed: run $0 install" >&2
      exit 1
    fi
    free="$(gpu_free || true)"
    if [[ "$free" =~ ^[0-9]+$ ]] && ((free < gpu_needed)); then
      echo "the GPU has $free MiB of free memory and Voxtral needs $gpu_needed: close what uses it, as nvidia-smi lists" >&2
      exit 1
    fi
    systemd-run --user --unit="$unit" --collect "${no_block[@]}" "${description[@]}" \
      --property=Type=exec \
      --property=Restart=on-failure \
      --property=RestartSec="$restart_after" \
      --property=StartLimitIntervalSec="$starts_within" \
      --property=StartLimitBurst="$starts_at_most" \
      --property=TimeoutStartSec="$ready_within" \
      --property=ExecStartPost="sh -c '$health'" \
      --setenv=VLLM_USE_FLASHINFER_SAMPLER=0 \
      --setenv=HF_HUB_OFFLINE=1 \
      --setenv=VLLM_NO_USAGE_STATS=1 \
      --setenv=PATH="$PATH" \
      --setenv=UV_PROJECT_ENVIRONMENT="$UV_PROJECT_ENVIRONMENT" \
      uv run --project "$project" --frozen --offline \
        vllm serve "$snapshot" --served-model-name "$model" --omni --host "$host" --port "$port"
    ;;
  wait)
    while state="$(active)"; [[ "$state" != active ]]; do
      if [[ "$state" != *activating && -z "$(property Job)" && "$(active)" == "$state" ]]; then
        echo "its unit, $unit, has stopped: run $0 logs to see why" >&2
        exit 1
      fi
      sleep "$health_every"
    done
    ;;
  stop)
    if [[ "$state" != inactive ]]; then
      systemctl --user stop "$unit"
    fi
    ;;
  release)
    if [[ "$(systemctl --user show --property=Description --value "$unit")" == "$owned" ]]; then
      systemctl --user stop --no-block "$unit"
    fi
    ;;
  status) systemctl --user --no-pager status "$unit" ;;
  logs) journalctl --user -u "$unit" -n 40 --no-pager ;;
  *) echo "usage: $0 install|start [--no-block] [--owned]|wait|stop|release|status|logs" >&2; exit 2 ;;
esac
