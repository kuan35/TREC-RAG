#!/usr/bin/env bash
# 煙霧測試：用 OpenAI API key 跑 3 題，對照 W5c-pilot 的同 3 題。
#
#   bash .w5fork/scripts/api_smoke.sh [模型名]   （在 integrated-pipeline 根目錄跑）
#
# 3 題的挑法覆蓋三種行為：499 一輪就主動結束、224 跑五輪、407 讀滿 60 篇。
# 跑完先看結構（句數／詞數／引用），要分數再跑 eval（見結尾提示）。
# 通過標準：與 W5c-pilot 的差落在判官噪音 0.019 內。
set -euo pipefail
# W5c-pilot 的產物與 runs/ 都在主 repo，程式碼在 .w5fork/src —— cwd 必須是主 repo 根目錄
cd "$(dirname "$0")/../.."

set -a; source .env.local; set +a
: "${OPENAI_API_KEY:?OPENAI_API_KEY 不在 .env.local，先加進去}"

# 預設用跟 W5c-pilot 完全同名的模型 —— 等價性測試就是要同名比
MODEL="${1:-gpt-5.6-sol}"

# fail-fast：模型名打錯就不要浪費 20 分鐘。
# 清單有 130+ 個模型且未排序，curl 截斷會誤判 —— 所以落地成檔案再用 json 驗。
MODELS_JSON=$(mktemp)
for i in 1 2 3; do
  curl -s -m 30 https://api.openai.com/v1/models \
    -H "Authorization: Bearer $OPENAI_API_KEY" -o "$MODELS_JSON" && \
  /home/intern/miniconda3/bin/python -c "import json,sys; json.load(open('$MODELS_JSON'))" 2>/dev/null && break
  echo "模型清單抓取失敗，重試 $i/3"; sleep 2
done
if ! /home/intern/miniconda3/bin/python -c "
import json,sys
ids={m['id'] for m in json.load(open('$MODELS_JSON'))['data']}
sys.exit(0 if '$MODEL' in ids else 1)"; then
  echo "✗ API 帳號裡沒有模型「$MODEL」。gpt-5.6* 系列可用的："
  /home/intern/miniconda3/bin/python -c "
import json
print('\n'.join(sorted(m['id'] for m in json.load(open('$MODELS_JSON'))['data'] if m['id'].startswith('gpt-5.6'))))"
  rm -f "$MODELS_JSON"; exit 1
fi
rm -f "$MODELS_JSON"
echo "✓ 模型 $MODEL 存在，開跑（3 題約 15–25 分鐘）"

SMOKE_TOPICS=runs/ladder/.smoke3-topics.tsv
awk -F'\t' '$1==499||$1==224||$1==407' \
  /tmp2/intern/kuan/TREC-RAG/data/topics/rag25-topics-dev.tsv > "$SMOKE_TOPICS"
[ "$(wc -l < "$SMOKE_TOPICS")" -eq 3 ] || { echo "✗ 題目檔不是 3 列"; exit 1; }

# 旗標照抄 W5c-pilot 的 config.json；verify 模式從它的 trace 反推是 weaken
# （rewritten 25 / dropped 0）。DENSE_* 是 W5c 的「60 篇 × 1200 字」。
DENSE_DOCS=60 DENSE_CHARS=1200 \
npx tsx .w5fork/src/trec-rag-2026/agentic-rag/run_iterative_entry.ts \
  --run-id W5c-apismoke \
  --output-dir runs/ladder/W5c-apismoke \
  --topics "$SMOKE_TOPICS" \
  --qrels-dir /tmp2/intern/kuan/TREC-RAG/data/qrels \
  --team-id pi-serini \
  --resume \
  --sidecar-url http://127.0.0.1:8767 \
  --llm-provider openai_llm \
  --llm-model "$MODEL" \
  --layer-rerank --layer-passages \
  --layer-checklist .w5fork/checklist-dev22.jsonl \
  --layer-verify --verify-mode weaken \
  --answer-style dense \
  --initial-docs 12 --docs-per-iteration 10 \
  --max-documents-read 60 --max-iterations 6

/home/intern/miniconda3/bin/python .w5fork/scripts/api_smoke_compare.py
