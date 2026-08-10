#!/usr/bin/env bash
# Evaluate one ladder rung: retrieval dual-yardstick (free, local) + answer
# quality via the unified RAGDoll evaluator with a chosen judge.
# Usage: eval_rung.sh <rung-id> <judge>   e.g. eval_rung.sh R0-base nchc:gpt-oss-120b
set -uo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TREC=/tmp2/intern/kuan/TREC-RAG
SCRATCH=/tmp/claude-1019/-tmp2-intern-kuan/8e82e1a1-8452-4a45-8bfb-082b6ffbeac4/scratchpad
RUNG="$1"; JUDGE="$2"
RUN_DIR="$ROOT_DIR/runs/ladder/$RUNG"
OUT_DIR="$ROOT_DIR/runs/eval"
mkdir -p "$OUT_DIR"
cd "$TREC"
set -a; source .env.local; set +a

echo "== [$RUNG] retrieval (rel>=1 pytrec_eval, original + extended qrels) =="
.venv/bin/python3 src/evaluate.py "$RUN_DIR/candidate_pool_top1000.trec" \
  | tee "$OUT_DIR/$RUNG.retrieval-orig.txt"
.venv/bin/python3 src/evaluate.py "$RUN_DIR/candidate_pool_top1000.trec" \
  runs/retrieval/extended_qrels/*.qrels \
  | tee "$OUT_DIR/$RUNG.retrieval-ext.txt"

echo "== [$RUNG] her metrics.json (rel>=2 yardstick) =="
python3 -c "import json;m=json.load(open('$RUN_DIR/metrics.json'));print(json.dumps(m['arithmetic_mean_across_qrels'],indent=1))" \
  | tee "$OUT_DIR/$RUNG.retrieval-rel2.txt"

JTAG=$(echo "$JUDGE" | tr ':.' '--')
echo "== [$RUNG] answer quality (judge $JUDGE) =="
.venv/bin/python3 -u "$SCRATCH/ragdoll_evaluate.py" \
  "$RUN_DIR/rag_output_trec_rag_2026.jsonl" \
  --out "$OUT_DIR/$RUNG.$JTAG" --judge "$JUDGE"
echo "EVAL_RUNG_DONE $RUNG $JUDGE"
