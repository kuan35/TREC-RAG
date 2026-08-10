#!/usr/bin/env bash
# For each headline rung (R0, R4, R5): once codex is logged in AND the rung
# is DONE, run its codex:gpt-5.5 evaluation exactly once. Exit when all done.
set -u
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CODEX=/tmp2/intern/kuan/tools/codex-cli/node_modules/.bin/codex
while true; do
  if "$CODEX" login status 2>&1 | grep -q "Logged in"; then
    all_done=1
    for rung in R0-base R4-verify R5-terra; do
      mark="$ROOT_DIR/runs/eval/.codex55-$rung"
      if [[ -f "$mark" ]]; then continue; fi
      if [[ -f "$ROOT_DIR/runs/ladder/$rung/DONE.marker" ]]; then
        touch "$mark"
        "$ROOT_DIR/scripts/eval_rung.sh" "$rung" codex:gpt-5.5 \
          >> "$ROOT_DIR/runs/eval/codex55.$rung.log" 2>&1
        echo "codex55 eval finished for $rung $(date)" >> "$ROOT_DIR/runs/eval/codex55.done"
      else
        all_done=0
      fi
    done
    [[ $all_done -eq 1 ]] && exit 0
  fi
  sleep 300
done
