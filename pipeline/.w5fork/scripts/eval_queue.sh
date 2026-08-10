#!/usr/bin/env bash
# Sequential gpt-oss (free) evaluation queue: whenever a ladder rung finishes,
# evaluate it once. Fully autonomous - survives any client disconnect.
set -u
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNGS=(R0-base R1-rerank R2-passages R3-checklist R4-verify R5-terra)
while true; do
  all_done=1
  for rung in "${RUNGS[@]}"; do
    mark="$ROOT_DIR/runs/eval/.osseval-$rung"
    [[ -f "$mark" ]] && continue
    if [[ -f "$ROOT_DIR/runs/ladder/$rung/DONE.marker" ]]; then
      touch "$mark"
      "$ROOT_DIR/scripts/eval_rung.sh" "$rung" nchc:gpt-oss-120b \
        >> "$ROOT_DIR/runs/eval/$rung.osseval.log" 2>&1
    else
      all_done=0
    fi
  done
  [[ $all_done -eq 1 ]] && { echo "EVALQ_ALL_DONE $(date)" >> "$ROOT_DIR/runs/eval/evalq.done"; exit 0; }
  sleep 120
done
