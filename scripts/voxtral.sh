#!/usr/bin/env bash
set -euo pipefail
unit=aican-voxtral
host=127.0.0.1
port=8123
model=mistralai/Voxtral-4B-TTS-2603
environment="$(cd "$(dirname "$0")/voxtral" && pwd)"
ready_within=600
health_every=1
health_timeout=2
state="$(systemctl --user is-active "$unit" || true)"
case "${1:-}" in
  install)
    uv sync --project "$environment" --frozen
    uv run --project "$environment" --frozen hf download "$model"
    ;;
  start)
    no_block=()
    if [[ "${2:-}" == --no-block ]]; then
      no_block=(--no-block)
    fi
    case "$state" in
      active) exit 0 ;;
      activating) exec systemctl --user start "${no_block[@]}" "$unit" ;;
    esac
    systemd-run --user --unit="$unit" --collect "${no_block[@]}" \
      --property=Type=exec \
      --property=TimeoutStartSec="$ready_within" \
      --property=ExecStartPost="curl --silent --fail --output /dev/null --retry-connrefused --retry-all-errors --retry $ready_within --retry-delay $health_every --retry-max-time $ready_within --max-time $health_timeout http://$host:$port/health" \
      --setenv=VLLM_USE_FLASHINFER_SAMPLER=0 \
      --setenv=HF_HUB_OFFLINE=1 \
      --setenv=PATH="$PATH" \
      uv run --project "$environment" --frozen --offline \
        vllm serve "$model" --omni --host "$host" --port "$port"
    ;;
  stop)
    if [[ "$state" != inactive ]]; then
      systemctl --user stop "$unit"
    fi
    ;;
  status) systemctl --user --no-pager status "$unit" ;;
  logs) journalctl --user -u "$unit" -n 40 --no-pager ;;
  *) echo "usage: $0 install|start [--no-block]|stop|status|logs" >&2; exit 2 ;;
esac
