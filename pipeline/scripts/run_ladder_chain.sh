#!/usr/bin/env bash
# 依序跑多個版本的完整 dev22，一個跑完才跑下一個。
#
#   bash scripts/run_ladder_chain.sh V0 V1 V2
#
# 順序跑而不是並行：三個版本共用同一個 NCHC LLM 端點與 Pyserini REST，
# 並行會互相搶 rate limit，反而更慢且更容易出現 judge fallback。
#
# 每個版本的 log 在 runs/ladder/<版本>.log，全域進度在 runs/ladder/chain.log。
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
mkdir -p runs/ladder

CHAIN_LOG="runs/ladder/chain.log"
: > "$CHAIN_LOG"

say() { echo "[$(date -u +%H:%M:%SZ)] $*" | tee -a "$CHAIN_LOG"; }

say "chain start: $*"
for V in "$@"; do
  START=$(date +%s)
  say "=== $V 開始 ==="
  if bash scripts/run_ladder.sh "$V" > "runs/ladder/$V.log" 2>&1; then
    OK=$(python3 -c "import json;print(json.load(open('runs/ladder/$V/validation.json'))['output_count'])" 2>/dev/null || echo "?")
    say "=== $V 完成（$(( ($(date +%s)-START)/60 )) 分鐘，$OK/22 題）==="
    # 跑完立刻算檢索指標，省得之後還要一個一個開
    python3 - "$V" <<'PY' 2>>"$CHAIN_LOG" | tee -a "$CHAIN_LOG"
import json,sys
v=sys.argv[1]
m=json.load(open(f"runs/ladder/{v}/metrics.json"))["arithmetic_mean_across_qrels"]
print(f"  {v}  nDCG@10={m['ndcg_10']:.4f}  R@100={m['recall_100']:.4f}  "
      f"R@1000={m['recall_1000']:.4f}  MAP={m['map']:.4f}  MRR={m['mrr']:.4f}")
PY
  else
    say "=== $V 失敗（見 runs/ladder/$V.log）==="
  fi
done
say "chain done"
