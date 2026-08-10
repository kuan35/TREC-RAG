#!/usr/bin/env bash
# RAG 正式 119 題：W5c 配置、模型走 OpenAI API（gpt-5.6-sol）。
#
#   bash .w5fork/scripts/w5c_official119.sh [片數]   （在 integrated-pipeline 根目錄跑）
#
# 放行依據：3 題煙霧測試 V_strict 平均 +0.0432（門檻 ≥ −0.019）、FS 96.5%（門檻 ≥ 90%）。
# 分片安全性與 run_ladder_par.sh 同一套理由：產物逐題落地、--resume 不互踩，
# 最後用完整題目清單補跑一次做彙整。
set -euo pipefail
cd "$(dirname "$0")/../.."

set -a; source .env.local; set +a
: "${OPENAI_API_KEY:?OPENAI_API_KEY 不在 .env.local}"

SHARDS="${1:-4}"
TOPICS=/tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv
OUT=runs/ladder/W5c-official119
mkdir -p "$OUT/.shards"

# PYSERINI_TOKENS（逗號分隔）有設時逐片輪替 —— 跟 run_ladder_par.sh 同一套做法：
# 不能直接覆蓋 PYSERINI_API_TOKEN（腳本開頭 source .env.local 會蓋回去），
# 所以各片給獨立變數名，用 runner 原生的 --pyserini-token-env 指過去。
IFS=',' read -ra TOKENS <<< "${PYSERINI_TOKENS:-}"
NTOK=${#TOKENS[@]}
# SIDECARS（逗號分隔）有設時逐片輪替 —— 機器上有兩個同版 ML sidecar（8765/8767，
# API 逐端點驗證相容），分散編碼鎖的排隊；預設維持單一 8767。
IFS=',' read -ra SIDECARS <<< "${SIDECARS:-http://127.0.0.1:8767}"
NSC=${#SIDECARS[@]}

run_entry() {  # $1 = topics 檔, $2 = log 檔, $3 = 片編號（token 輪替用，可省）
  local tok_args=()
  if [ "$NTOK" -ge 1 ] && [ -n "${3:-}" ]; then
    export "W5C_PYS_TOKEN_$3"="${TOKENS[$(( $3 % NTOK ))]}"
    tok_args=(--pyserini-token-env "W5C_PYS_TOKEN_$3")
  fi
  DENSE_DOCS=60 DENSE_CHARS=1200 ANSWER_QUALITY_GATE="${ANSWER_QUALITY_GATE:-1}" \
  npx tsx .w5fork/src/trec-rag-2026/agentic-rag/run_iterative_entry.ts \
    --run-id W5c-official119 \
    --output-dir "$OUT" \
    --topics "$1" \
    "${tok_args[@]}" \
    --qrels-dir /tmp2/intern/kuan/TREC-RAG/data/qrels \
    --team-id pi-serini \
    --resume \
    --sidecar-url "${SIDECARS[$(( ${3:-0} % NSC ))]}" \
    --llm-provider openai_llm \
    --llm-model gpt-5.6-sol \
    --layer-rerank --layer-passages \
    --layer-checklist .w5fork/checklist-official119.jsonl \
    --layer-verify --verify-mode weaken \
    --answer-style dense \
    --initial-docs 12 --docs-per-iteration 10 \
    --max-documents-read 60 --max-iterations 6 \
    > "$2" 2>&1
}

# checklist 是逐題查表的（沒有就空清單），官方題目的 checklist 若還沒生，
# 先擋下來 —— 沒有 checklist 的 W5c 不是 W5c。
if [ ! -s .w5fork/checklist-official119.jsonl ]; then
  echo "✗ 缺 .w5fork/checklist-official119.jsonl —— 官方 119 題的面向檢查表還沒生成。"
  echo "  先跑 checklist 生成（見 .w5fork/scripts/ 的 checklist 生成腳本），或問這份該從哪來。"
  exit 1
fi

rm -f "$OUT/.shards"/shard_*.tsv
i=0
while IFS= read -r line; do
  printf '%s\n' "$line" >> "$OUT/.shards/shard_$((i % SHARDS)).tsv"
  i=$((i + 1))
done < "$TOPICS"

PIDS=()
for s in $(seq 0 $((SHARDS - 1))); do
  f="$OUT/.shards/shard_$s.tsv"
  [ -s "$f" ] || continue
  echo "片 $s：$(grep -c '' "$f") 題 → $OUT/.shards/shard_$s.log"
  run_entry "$f" "$OUT/.shards/shard_$s.log" "$s" &
  PIDS+=($!)
done

fail=0
for p in "${PIDS[@]}"; do wait "$p" || fail=$((fail + 1)); done
[ "$fail" -eq 0 ] || echo "⚠️ 有 $fail 片非正常結束，看 $OUT/.shards/shard_*.log"

echo "── 彙整（完整清單 + resume；閘門關閉 —— 救援輪寧收劣化答案也要湊齊 119 題）──"
ANSWER_QUALITY_GATE=0 run_entry "$TOPICS" "$OUT/.shards/assemble.log"
echo "W5C_OFFICIAL119_DONE $(date)"
