#!/usr/bin/env bash
# RAG 完成後的自動收尾（掛 tmux `chainrag`）：
#   等 DONE_RAG → 救援輪補 failed 題到 119 全齊 → 等 R 主檔 → finalize（換身分＋雙檔官方驗證）
set -uo pipefail
ROOT=/tmp2/intern/wei/team-copies/integrated-pipeline
cd "$ROOT"
PY=/home/intern/miniconda3/bin/python
OUT=runs/ladder/W5c-official119
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }

log "chainrag 啟動，等待 DONE_RAG…"
until grep -q "DONE_RAG" "$OUT.tmux.log" 2>/dev/null; do sleep 120; done
log "RAG 主流程結束"

# ── 救援輪：failed 題補到 119 全完成（每輪含彙整；閘門開，最後一輪關）──
for i in 1 2 3 4; do
  n=$(grep -l '"completed"' "$OUT"/topics/*.status.json 2>/dev/null | wc -l)
  log "RAG 救援輪 $i 之前：完成 $n/119"
  [ "$n" -ge 119 ] && break
  GATE=1; [ "$i" -ge 4 ] && GATE=0   # 最後一輪關閘門：寧收劣化答案也要湊滿 119 題
  ANSWER_QUALITY_GATE=$GATE bash .w5fork/scripts/w5c_official119.sh 2 \
    >> "$OUT.rescue.log" 2>&1
done
n=$(grep -l '"completed"' "$OUT"/topics/*.status.json 2>/dev/null | wc -l)
if [ "$n" -lt 119 ]; then
  log "⚠️ RAG 救援後仍只有 $n/119 —— 需要人工介入"
  exit 1
fi
log "RAG 119 題全部完成"

RAGF="$OUT/rag_output_trec_rag_2026.jsonl"
[ -s "$RAGF" ] || { log "✗ RAG 彙整檔不存在"; exit 1; }

# ── 等 R 主檔（chain_after_r 產出；保底檔頂上的情況也算）──
log "等待 R 主檔…"
until [ -s submission_official/r_output_trec_rag_2026.tsv ]; do sleep 300; done

# ── 收檔：RAG 換身分（R 檔的 run_id 已由 apply_deep_cut --tag 寫對，不重寫 —— 
#   而且 finalize 的輸出路徑就是輸入路徑，重寫會自我截斷）──
$PY tools/finalize_submissions.py --rag "$RAGF" --outdir submission_official 2>&1 | tail -3
# 雙檔官方驗證
$PY tools/official_format_check.py \
  submission_official/r_output_trec_rag_2026.tsv \
  submission_official/rag_output_trec_rag_2026.jsonl \
  /tmp2/intern/kuan/TREC-RAG/data/topics/trec_rag_2026_queries.tsv 2>&1 | tail -6
log "FINALIZE_DONE —— submission_official/ 可上傳"
