#!/usr/bin/env bash
# Backfill codex:gpt-5.5 (headline judge) for the middle rungs so every row in
# the deck shares one yardstick. Runs strictly after the primary rungs finish.
set -u
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
until [[ -f runs/eval/R4b-weaken.codex-gpt-5-5.summary.json ]]; do sleep 120; done
for rung in R1-rerank R2-passages R3-checklist; do
  [[ -f "runs/eval/$rung.codex-gpt-5-5.summary.json" ]] && continue
  scripts/eval_rung.sh "$rung" codex:gpt-5.5 >> "runs/eval/codex55.$rung.log" 2>&1
done
echo "BACKFILL_DONE $(date)" >> runs/eval/backfill.done
