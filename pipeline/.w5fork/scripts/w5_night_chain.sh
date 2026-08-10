#!/usr/bin/env bash
# Autonomous overnight chain: W5-C eval -> pick winner (A vs C by V_strict)
# -> full Sol run on the winning config (codex subscription, zero API).
set -u
ROOT=/tmp2/intern/kuan/team-stack-w4
cd "$ROOT"
until [ -f runs/ladder/W5C-deep-evidence/DONE.marker ]; do sleep 120; done
# resume any failed topics once
if ! python3 -c "import json,sys; sys.exit(0 if json.load(open('runs/ladder/W5C-deep-evidence/validation.json'))['ok'] else 1)"; then
  set -a; source .env.local; set +a
  npx tsx src/trec-rag-2026/agentic-rag/run_iterative_entry.ts --run-id W5C-deep-evidence --output-dir runs/ladder/W5C-deep-evidence --topics /tmp2/intern/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv --qrels-dir /tmp2/intern/kuan/TREC-RAG/data/qrels --team-id pi-serini --resume --sidecar-url http://127.0.0.1:8765 --layer-rerank --layer-passages --layer-checklist checklist-dev22.jsonl --layer-verify --verify-mode weaken --answer-style dense --layer-gapfill --max-documents-read 20 --max-iterations 4 --evidence-select setr >> runs/ladder/W5C-deep-evidence.log 2>&1
fi
# wait for the W5-B eval slot to free, then evaluate C
until [ -f runs/eval/W5B-gapfill.nchc-gpt-oss-120b.summary.json ]; do sleep 120; done
scripts/eval_rung.sh W5C-deep-evidence nchc:gpt-oss-120b > runs/eval/W5C.eval.log 2>&1
# pick winner by V_strict
WINNER=$(python3 - <<'PY'
import json
a=json.load(open('runs/eval/W5A-dense.nchc-gpt-oss-120b.summary.json'))['coverage']['strict_vital_score']
c=json.load(open('runs/eval/W5C-deep-evidence.nchc-gpt-oss-120b.summary.json'))['coverage']['strict_vital_score']
print('C' if c>=a else 'A')
PY
)
echo "winner=$WINNER" > runs/eval/w5_winner.txt
EXTRA=""
if [ "$WINNER" = "C" ]; then EXTRA="--layer-gapfill --max-documents-read 20 --max-iterations 4 --evidence-select setr"; fi
set -a; source .env.local; set +a
npx tsx src/trec-rag-2026/agentic-rag/run_iterative_entry.ts --run-id W5Sol --output-dir runs/ladder/W5Sol --topics /tmp2/intern/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv --qrels-dir /tmp2/intern/kuan/TREC-RAG/data/qrels --team-id pi-serini --force --sidecar-url http://127.0.0.1:8765 --layer-rerank --layer-passages --layer-checklist checklist-dev22.jsonl --layer-verify --verify-mode weaken --answer-style dense $EXTRA --llm-provider codex_llm --llm-model gpt-5.6-sol > runs/ladder/W5Sol.log 2>&1 && touch runs/ladder/W5Sol/DONE.marker
scripts/eval_rung.sh W5Sol nchc:gpt-oss-120b > runs/eval/W5Sol.eval.log 2>&1
echo "W5_NIGHT_CHAIN_DONE $(date)" >> runs/eval/night_chain.done
