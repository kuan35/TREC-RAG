#!/usr/bin/env bash
# W5 路線的「真正加證據」版本：把迭代參數一起放大，不是只調 --max-documents-read。
#
# 為什麼需要這支
# --------------
# 第一次嘗試（W5d24）只把 --max-documents-read 從 12 開到 24，結果**證據量沒有變**：
#
#     W5rep（上限12） 停止原因 max_documents_read × 22　讀 12 篇
#     W5d24（上限24） 停止原因 max_iterations × 19      讀 13 篇
#
# 上限一放寬，卡住的東西就換成 `--max-iterations 3`。每輪只讀 docs-per-iteration=4 篇、
# 初始 5 篇，所以三輪的天花板是 5+4×3=17 篇，judge 中途還會提前收手 → 實際只到 13。
# **光開文件數上限沒有用，迭代輪數才是真正的瓶頸。**
#
# 所以這一版四個旗標一起放大：
#     --initial-docs 12（原 5）  --docs-per-iteration 10（原 4）
#     --max-iterations 6（原 3） --max-documents-read 60（原 12）
# 天花板變成 12+10×6=72 篇，配上 DENSE_DOCS=40 讓寫手真的看得到那些證據。
#
# 對照組是 W5rep（讀 12 篇 → V_strict 0.4145）。要驗的假設：
# W5 路線輸給 V2 系列（0.4729）的 0.058，是不是就是證據量差的那 74 篇。
#
# ⚠️ 看分數之前先看側寫。讀取篇數沒有明顯上升就代表旗標又沒生效，
#    這時候分數的任何變化都只是跑跑之間的隨機變異（同設定重跑實測差 0.024）。
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT=$PWD
FORK=$ROOT/.w5fork
TREC=/tmp2/intern/wei/team-copies/kuan/TREC-RAG
RID="${RID:-W5deep}"
OUT=$ROOT/runs/ladder/$RID
TOK=$(grep '^PYSERINI_API_TOKEN=' "$ROOT/.env.local" | cut -d= -f2)

cd "$FORK"
set -a; source "$TREC/.env.local" 2>/dev/null; set +a
export PYSERINI_API_TOKEN="$TOK"
export DENSE_DOCS="${DENSE_DOCS:-40}"

for p in 1 2 3 4; do
  n=$(grep -l completed "$OUT"/topics/*.status.json 2>/dev/null | wc -l)
  [ "$n" -ge 22 ] && break
  MODE=--resume; [ "$p" -eq 1 ] && [ "$n" -eq 0 ] && MODE=--force
  npx tsx src/trec-rag-2026/agentic-rag/run_iterative_entry.ts \
    --run-id "$RID" --output-dir "$OUT" \
    --topics "$TREC/data/topics/rag25-topics-dev.tsv" --qrels-dir "$TREC/data/qrels" \
    --team-id pi-serini $MODE \
    --initial-docs "${INIT_DOCS:-12}" --docs-per-iteration "${PER_ITER:-10}" --max-iterations "${MAX_ITER:-6}" --max-documents-read "${MAX_DOCS:-60}" \
    --sidecar-url http://127.0.0.1:8767 --layer-rerank --layer-passages \
    --layer-checklist "$FORK/checklist-dev22.jsonl" --layer-verify --verify-mode weaken \
    --answer-style dense --llm-provider codex_llm --llm-model gpt-5.6-sol
  echo "第 $p 輪後：$(grep -l completed "$OUT"/topics/*.status.json 2>/dev/null | wc -l)/22"
done

cd "$ROOT"
echo
echo "════ 側寫（先看這個，讀取篇數沒上升就別看分數）════"
python3 - "$OUT" <<'PY'
import json, glob, statistics, sys, collections
o = sys.argv[1]
reads = [json.load(open(p))["documents_read_successful"] for p in glob.glob(f"{o}/topics/*.final_read_docs_trace.json")]
stops = collections.Counter(json.load(open(p)).get("stop_reason", "?")
                            for p in glob.glob(f"{o}/topics/*.status.json")
                            if json.load(open(p)).get("status") == "completed")
rows = [json.loads(l) for l in open(f"{o}/rag_output_trec_rag_2026.jsonl")]
print(f"  讀 {statistics.median(reads):.0f} 篇（範圍 {min(reads)}–{max(reads)}）　W5rep 是 12")
print(f"  停止原因 {dict(stops)}")
print(f"  句數 {statistics.median([len(r['answer']) for r in rows]):.0f}"
      f"　詞數 {statistics.median([sum(len(s['text'].split()) for s in r['answer']) for r in rows]):.0f}"
      f"　引用 {statistics.median([len(r['references']) for r in rows]):.0f} 篇（W5rep 是 12）")
PY

echo
echo "════ 評分 ════"
bash scripts/refill_eval.sh "$RID"
python3 tools/paired_compare.py W5rep "$RID"
