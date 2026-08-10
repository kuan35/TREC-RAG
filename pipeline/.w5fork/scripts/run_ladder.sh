#!/usr/bin/env bash
# Ablation ladder R0-R4 (dev22, NCHC gpt-oss). Sequential; each rung resumes
# if its output dir already exists (safe to relaunch after interruption).
set -uo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
set -a; source .env.local; set +a
TOPICS=/tmp2/intern/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv
QRELS=/tmp2/intern/kuan/TREC-RAG/data/qrels
SIDECAR=http://127.0.0.1:8765
CHECKLIST=checklist-dev22.jsonl
COMMON=(--topics "$TOPICS" --qrels-dir "$QRELS" --team-id pi-serini)

run_rung() {
  local id="$1"; shift
  local out="runs/ladder/$id"
  if [[ -f "$out/DONE.marker" ]]; then echo "[$id] already done"; return 0; fi
  local mode=(--force)
  [[ -d "$out/topics" ]] && mode=(--resume)
  echo "[$id] start $(date -u +%H:%M:%S) mode=${mode[*]}"
  if npx tsx src/trec-rag-2026/agentic-rag/run_iterative_entry.ts \
      --run-id "$id" --output-dir "$out" "${COMMON[@]}" "${mode[@]}" "$@" \
      > "runs/ladder/$id.log" 2>&1; then
    touch "$out/DONE.marker"; echo "[$id] DONE $(date -u +%H:%M:%S)"
  else
    echo "[$id] FAILED $(date -u +%H:%M:%S) (exit $?)"; return 1
  fi
}

mkdir -p runs/ladder
run_rung R0-base
run_rung R1-rerank      --sidecar-url "$SIDECAR" --layer-rerank
run_rung R2-passages    --sidecar-url "$SIDECAR" --layer-rerank --layer-passages
run_rung R3-checklist   --sidecar-url "$SIDECAR" --layer-rerank --layer-passages --layer-checklist "$CHECKLIST"
run_rung R4-verify      --sidecar-url "$SIDECAR" --layer-rerank --layer-passages --layer-checklist "$CHECKLIST" --layer-verify
echo "LADDER_ALL_DONE $(date -u +%H:%M:%S)"
